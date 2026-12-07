from celery import Celery
from .config import REDIS_URL
from .engine import execute_campaign, process_due

celery = Celery('campaignflow', broker=REDIS_URL)
celery.conf.update(task_serializer='json', accept_content=['json'], task_ignore_result=True, timezone='UTC', broker_connection_retry_on_startup=True, beat_schedule={'due-campaigns': {'task':'app.tasks.scan_due','schedule':15.0}})

@celery.task(name='app.tasks.run_campaign', autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def run_campaign(campaign_id):
    return execute_campaign(campaign_id)

@celery.task(name='app.tasks.scan_due')
def scan_due():
    return process_due()
