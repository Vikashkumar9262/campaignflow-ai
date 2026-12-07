import hashlib
import random
import logging
import math
from sqlalchemy import select, update, func, or_, Integer
from jinja2 import Environment, StrictUndefined
from markupsafe import escape
from .db import Session
from .models import Customer, Campaign, Message, now
from .config import KAFKA_BOOTSTRAP

log = logging.getLogger(__name__)
# User text is never executed as Jinja source. Only fixed, escaped template is compiled.
TEMPLATE = Environment(autoescape=True, undefined=StrictUndefined).from_string('''<!doctype html><html><body style="font-family:Arial,sans-serif;background:#f1f5f9;padding:24px"><main style="max-width:600px;margin:auto;background:white;padding:30px"><h1 style="color:#146c60">{{ subject }}</h1><p>Hello {{ name }},</p><p style="white-space:pre-wrap">{{ body }}</p><p style="font-size:12px;color:#64748b">CampaignFlow AI — simulated email preview only.</p></main></body></html>''')

def personalize(text, customer):
    return text.replace('{{name}}', customer.name).replace('{{city}}', customer.city)

def render_email(subject, body, customer):
    return TEMPLATE.render(subject=subject, body=personalize(body, customer), name=customer.name)

def audience_query(city='', min_spend=0):
    q = select(Customer).where(Customer.consent.is_(True), Customer.spend >= min_spend)
    if city:
        q = q.where(func.lower(Customer.city) == city.strip().lower())
    return q.order_by(Customer.id)

def publish_events(events):
    if not KAFKA_BOOTSTRAP or not events:
        return
    producer = None
    try:
        import json
        from kafka import KafkaProducer
        producer = KafkaProducer(bootstrap_servers=KAFKA_BOOTSTRAP.split(','), value_serializer=lambda x: json.dumps(x).encode(), request_timeout_ms=3000, api_version_auto_timeout_ms=3000, max_block_ms=3000)
        for event in events:
            producer.send('campaign.events', event)
        producer.flush(timeout=5)
    except Exception:
        log.exception('Optional Kafka mirror failed; database results remain committed')
    finally:
        if producer:
            producer.close(timeout=1)

def execute_campaign(campaign_id):
    events = []
    with Session.begin() as db:
        # Claim and finish in one transaction. Concurrent retries cannot duplicate messages.
        claim = db.execute(update(Campaign).where(Campaign.id == campaign_id, Campaign.status.in_(['queued', 'scheduled']), or_(Campaign.scheduled_at.is_(None), Campaign.scheduled_at <= now())).values(status='running'))
        if claim.rowcount != 1:
            return {'processed': False, 'campaign_id': campaign_id}
        c = db.get(Campaign, campaign_id)
        people = db.scalars(audience_query(c.city, c.min_spend)).all()
        # Stable pseudorandom A/B assignment, independent of simulated engagement draws.
        for person in people:
            digest = hashlib.sha256(f'{c.id}:{person.id}'.encode()).digest()
            variant = 'B' if c.subject_b and digest[0] % 2 else 'A'
            rng = random.Random(int.from_bytes(digest[1:9], 'big'))
            subject = personalize(c.subject_b if variant == 'B' else c.subject_a, person)
            delivered = rng.random() < .97
            opened = delivered and rng.random() < (.48 if variant == 'B' else .35)
            clicked = opened and rng.random() < .30
            converted = clicked and rng.random() < .18
            db.add(Message(campaign_id=c.id, customer_id=person.id, variant=variant, subject=subject, html=render_email(subject, c.body, person), delivered=delivered, opened=opened, clicked=clicked, converted=converted))
            for kind, flag in [('attempted', True), ('delivered', delivered), ('opened', opened), ('clicked', clicked), ('converted', converted)]:
                if flag:
                    events.append({'campaign_id': c.id, 'customer_id': person.id, 'variant': variant, 'type': kind, 'simulated': True})
        c.status = 'completed'
        c.completed_at = now()
    publish_events(events)
    return {'processed': True, 'campaign_id': campaign_id, 'recipients': len(people)}

def process_due():
    with Session() as db:
        ids = db.scalars(select(Campaign.id).where(Campaign.status.in_(['scheduled','queued']), or_(Campaign.scheduled_at.is_(None), Campaign.scheduled_at <= now())).order_by(Campaign.id)).all()
    return [execute_campaign(i) for i in ids]

def metrics(db, campaign_id=None, variant=None):
    query = select(func.count(Message.id), *[func.coalesce(func.sum(col.cast(Integer)), 0) for col in (Message.delivered, Message.opened, Message.clicked, Message.converted)])
    if campaign_id is not None:
        query = query.where(Message.campaign_id == campaign_id)
    if variant:
        query = query.where(Message.variant == variant)
    attempted, delivered, opened, clicked, converted = map(int, db.execute(query).one())
    rate = lambda n,d: round(100*n/d, 2) if d else 0
    return dict(attempted=attempted, delivered=delivered, opened=opened, clicked=clicked, converted=converted, delivery_rate=rate(delivered,attempted), open_rate=rate(opened,delivered), click_rate=rate(clicked,delivered), conversion_rate=rate(converted,delivered))

def ab_test(a,b):
    n1,n2 = a['delivered'], b['delivered']; x1,x2 = a['opened'],b['opened']
    if min(n1,n2) == 0:
        return {'p_value': None, 'conclusion': 'Both variants need delivered messages.'}
    p = (x1+x2)/(n1+n2)
    expected = [n1*p,n1*(1-p),n2*p,n2*(1-p)]
    if min(expected) < 5:
        return {'p_value': None, 'conclusion': 'Insufficient sample for normal approximation.'}
    z = (x2/n2-x1/n1)/math.sqrt(p*(1-p)*(1/n1+1/n2))
    pval = math.erfc(abs(z)/math.sqrt(2))
    return {'p_value': round(pval,6), 'conclusion': ('B' if z>0 else 'A')+' has a higher simulated open rate (p < 0.05).' if pval < .05 else 'No statistically significant difference in simulated open rates.'}
