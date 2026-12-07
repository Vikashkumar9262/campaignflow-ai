import os
import tempfile
from pathlib import Path
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient

TEMP = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///'+str(Path(TEMP.name)/'test.db')
os.environ['ADMIN_TOKEN'] = 'test-token'
os.environ['TASK_MODE'] = 'inline'
os.environ['AI_API_KEY'] = ''
os.environ['KAFKA_BOOTSTRAP'] = ''
from app.main import app
from app.db import Base, engine
from app.engine import execute_campaign, ab_test

H={'Authorization':'Bearer test-token'}
@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c

def add(c,email='yes@example.test',consent=True):
    return c.post('/api/customers',headers=H,json={'name':'<script>bad</script>','email':email,'city':'Pune','spend':1000,'consent':consent})
def draft(c):
    return c.post('/api/campaigns',headers=H,json={'name':'Test','subject_a':'Hello {{name}}','subject_b':'Offer B','body':'{{city}} {{7*7}}','city':'Pune','min_spend':500}).json()['id']

def test_health_auth(client):
    assert client.get('/health').json()['status']=='ok'
    assert client.get('/api/customers').status_code==401
    assert client.get('/api/customers',headers=H).status_code==200

def test_consent_segment_duplicate(client):
    assert add(client).status_code==201
    assert add(client).status_code==409
    assert add(client,'no@example.test',False).status_code==201
    assert client.get('/api/segments/preview?city=pune&min_spend=500',headers=H).json()['count']==1

def test_campaign_idempotent_and_escaped(client):
    add(client); add(client,'no@example.test',False); cid=draft(client)
    html=client.get(f'/api/campaigns/{cid}/preview',headers=H).json()['html']
    assert '<script>' not in html and '&lt;script&gt;' in html and '{{7*7}}' in html
    assert client.post(f'/api/campaigns/{cid}/run',headers=H).json()['recipients']==1
    assert not execute_campaign(cid)['processed']
    assert client.post(f'/api/campaigns/{cid}/run',headers=H).status_code==409
    assert client.get(f'/api/analytics/{cid}',headers=H).json()['totals']['attempted']==1
    assert 'simulated' in client.get('/api/reports/campaigns.csv',headers=H).text

def test_schedule_and_due(client):
    cid=draft(client)
    past=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()
    future=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
    assert client.post(f'/api/campaigns/{cid}/schedule',headers=H,json={'scheduled_at':past}).status_code==422
    assert client.post(f'/api/campaigns/{cid}/schedule',headers=H,json={'scheduled_at':future}).status_code==200
    assert client.post('/api/campaigns/process-due',headers=H).json()['results']==[]
    from app.db import Session
    from app.models import Campaign, now
    with Session.begin() as db: db.get(Campaign,cid).scheduled_at=now()-timedelta(seconds=1)
    assert client.post('/api/campaigns/process-due',headers=H).json()['results'][0]['processed']

def test_seed_import_and_ai(client):
    assert client.post('/api/customers/seed',headers=H).json()['added']==300
    assert client.post('/api/customers/seed',headers=H).json()['added']==0
    csv='name,email,city,spend,consent\nTest,test@example.test,Pune,10,true'
    assert client.post('/api/customers/import',headers=H,json={'content':csv}).json()['added']==1
    r=client.post('/api/ai/generate',headers=H,json={'product':'Shoes','offer':'10% off'}).json()
    assert r['source']=='template' and '{{name}}' in r['body']

def test_ab():
    assert ab_test({'delivered':0,'opened':0},{'delivered':0,'opened':0})['p_value'] is None
    assert ab_test({'delivered':100,'opened':20},{'delivered':100,'opened':60})['p_value']<.05

def test_sandbox_unconfigured(client,monkeypatch):
    monkeypatch.delenv('SENDGRID_API_KEY',raising=False)
    cid=draft(client)
    result=client.post(f'/api/campaigns/{cid}/validate-email',headers=H).json()
    assert result['sandbox'] is True and result['status']=='not_configured'
