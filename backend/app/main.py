import csv
import io
import hmac
import random
from contextlib import asynccontextmanager
from datetime import timezone
from fastapi import FastAPI, Depends, HTTPException, Body
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func, update, text
from sqlalchemy.exc import IntegrityError
from .config import ADMIN_TOKEN, CORS_ORIGINS, TASK_MODE
from .db import Base, engine, get_db
from .models import Customer, Campaign, Message, now
from .schemas import CustomerIn, CampaignIn, ScheduleIn, GenerateIn
from .engine import audience_query, execute_campaign, process_due, metrics, ab_test
from .ai import generate_copy

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    yield

app = FastAPI(title='CampaignFlow AI', version='1.0.0', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=['GET','POST','PATCH'], allow_headers=['Authorization','Content-Type'])
security = HTTPBearer(auto_error=False)
def auth(credentials: HTTPAuthorizationCredentials | None = Depends(security)):
    if not credentials or not hmac.compare_digest(credentials.credentials.encode(), ADMIN_TOKEN.encode()):
        raise HTTPException(401, 'Invalid operator token', headers={'WWW-Authenticate':'Bearer'})

from fastapi import APIRouter
api = APIRouter(prefix='/api', dependencies=[Depends(auth)])

@app.get('/health')
def health(db=Depends(get_db)):
    db.execute(text('SELECT 1'))
    return {'status':'ok','mode':'simulation','task_mode':TASK_MODE}

@api.get('/customers')
def customers(db=Depends(get_db)):
    return db.scalars(select(Customer).order_by(Customer.id).limit(1000)).all()

@api.post('/customers', status_code=201)
def add_customer(data:CustomerIn, db=Depends(get_db)):
    c=Customer(**data.model_dump()); db.add(c)
    try:
        db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409,'Email already exists')
    return c

@api.patch('/customers/{customer_id}/consent')
def consent(customer_id:int, value:bool=Body(embed=True), db=Depends(get_db)):
    c=db.get(Customer,customer_id)
    if not c: raise HTTPException(404,'Customer not found')
    c.consent=value; db.commit(); return c

@api.post('/customers/seed')
def seed(db=Depends(get_db)):
    rng=random.Random(42); added=0
    existing=set(db.scalars(select(Customer.email)).all())
    for i in range(1,301):
        email=f'customer{i}@example.test'
        if email not in existing:
            db.add(Customer(name=f'Demo Customer {i}',email=email,city=rng.choice(['Pune','Bengaluru','Delhi','Mumbai','Hyderabad']),spend=round(rng.uniform(0,15000),2),consent=rng.random()<.9)); added+=1
    db.commit(); return {'added':added}

@api.post('/customers/import')
def import_csv(content:str=Body(embed=True,max_length=200000),db=Depends(get_db)):
    reader=csv.DictReader(io.StringIO(content.lstrip('\ufeff')))
    if not reader.fieldnames or not {'name','email','city','spend','consent'}.issubset(reader.fieldnames):
        raise HTTPException(422,'CSV requires name,email,city,spend,consent')
    added=0; skipped=0; existing=set(db.scalars(select(Customer.email)).all())
    for i,row in enumerate(reader,2):
        if i>1001: raise HTTPException(422,'Maximum 1000 rows per import')
        try: data=CustomerIn.model_validate(row)
        except ValueError: raise HTTPException(422,f'Invalid data on CSV row {i}')
        if data.email in existing: skipped+=1; continue
        db.add(Customer(**data.model_dump())); existing.add(data.email); added+=1
    db.commit(); return {'added':added,'skipped':skipped}

@api.get('/segments/preview')
def segment(city:str='', min_spend:float=0, db=Depends(get_db)):
    query=audience_query(city,min_spend)
    return {'count':db.scalar(select(func.count()).select_from(query.subquery())), 'sample':db.scalars(query.limit(5)).all()}

@api.get('/campaigns')
def campaigns(db=Depends(get_db)):
    return db.scalars(select(Campaign).order_by(Campaign.id.desc())).all()

@api.post('/campaigns', status_code=201)
def create(data:CampaignIn,db=Depends(get_db)):
    c=Campaign(**data.model_dump()); db.add(c); db.commit(); return c

def transition(db,cid,**values):
    result=db.execute(update(Campaign).where(Campaign.id==cid,Campaign.status.in_(['draft','scheduled'])).values(**values))
    if result.rowcount!=1:
        raise HTTPException(409,'Campaign not found or cannot change from current status')
    db.commit()

@api.post('/campaigns/{cid}/schedule')
def schedule(cid:int,data:ScheduleIn,db=Depends(get_db)):
    if data.scheduled_at.tzinfo is None: raise HTTPException(422,'Include timezone in scheduled_at')
    at=data.scheduled_at.astimezone(timezone.utc).replace(tzinfo=None)
    if at<=now(): raise HTTPException(422,'Schedule must be in the future')
    transition(db,cid,status='scheduled',scheduled_at=at); return {'status':'scheduled'}

@api.post('/campaigns/{cid}/run')
def run(cid:int,db=Depends(get_db)):
    transition(db,cid,status='queued',scheduled_at=None)
    if TASK_MODE=='celery':
        from .tasks import run_campaign
        try: run_campaign.delay(cid)
        except Exception: raise HTTPException(503,'Queue unavailable; campaign remains queued for retry by scheduler')
        return {'status':'queued'}
    return execute_campaign(cid)

@api.post('/campaigns/process-due')
def due():
    if TASK_MODE=='celery':
        from .tasks import scan_due
        scan_due.delay(); return {'status':'queued'}
    return {'results':process_due()}

@api.get('/campaigns/{cid}/preview')
def preview(cid:int,db=Depends(get_db)):
    from .engine import render_email, personalize
    c=db.get(Campaign,cid)
    if not c: raise HTTPException(404,'Campaign not found')
    person=db.scalar(audience_query(c.city,c.min_spend).limit(1)) or Customer(name='Demo Customer',city='Pune',email='demo@example.test')
    return {'html':render_email(personalize(c.subject_a,person),c.body,person)}

@api.get('/analytics')
def analytics(db=Depends(get_db)):
    return {'simulation':True,'totals':metrics(db),'customers':db.scalar(select(func.count(Customer.id))),'consented':db.scalar(select(func.count(Customer.id)).where(Customer.consent.is_(True))), 'campaigns':db.scalar(select(func.count(Campaign.id)))}

@api.get('/analytics/{cid}')
def campaign_analytics(cid:int,db=Depends(get_db)):
    if not db.get(Campaign,cid): raise HTTPException(404,'Campaign not found')
    a,b=metrics(db,cid,'A'),metrics(db,cid,'B')
    return {'simulation':True,'totals':metrics(db,cid),'A':a,'B':b,'ab_test':ab_test(a,b)}

@api.get('/reports/campaigns.csv')
def report(db=Depends(get_db)):
    out=io.StringIO(); writer=csv.writer(out); fields=list(metrics(db).keys()); writer.writerow(['campaign_id','name','status','simulated',*fields])
    for c in db.scalars(select(Campaign).order_by(Campaign.id)):
        safe="'"+c.name if c.name.lstrip().startswith(('=','+','-','@')) else c.name
        writer.writerow([c.id,safe,c.status,True,*metrics(db,c.id).values()])
    return StreamingResponse(iter([out.getvalue()]), media_type='text/csv',headers={'Content-Disposition':'attachment; filename=campaign-report.csv'})

@api.post('/ai/generate')
async def ai(data:GenerateIn):
    return await generate_copy(data)

@api.post('/campaigns/{cid}/validate-email')
async def validate_email(cid:int,db=Depends(get_db)):
    from .providers import validate_sendgrid
    from .engine import render_email, personalize
    import httpx
    c=db.get(Campaign,cid)
    if not c: raise HTTPException(404,'Campaign not found')
    person=Customer(name='Sandbox Customer',city='Pune',email='sandbox-recipient@example.test')
    try:
        return await validate_sendgrid(personalize(c.subject_a,person),render_email(personalize(c.subject_a,person),c.body,person))
    except httpx.HTTPError:
        raise HTTPException(502,'SendGrid sandbox request failed')

app.include_router(api)
