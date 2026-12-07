"""Optional SendGrid validation only. This module never sends a live email."""
import os
import httpx

async def validate_sendgrid(subject: str, html: str):
    key = os.getenv('SENDGRID_API_KEY', '')
    sender = os.getenv('SENDGRID_FROM_EMAIL', '')
    if not key or not sender:
        return {'status': 'not_configured', 'sandbox': True, 'detail': 'Set SENDGRID_API_KEY and SENDGRID_FROM_EMAIL on the backend.'}
    payload = {'personalizations': [{'to': [{'email': 'sandbox-recipient@example.test'}]}], 'from': {'email': sender}, 'subject': subject, 'content': [{'type':'text/html','value':html}], 'mail_settings': {'sandbox_mode': {'enable':True}}}
    async with httpx.AsyncClient(timeout=15) as client:
        res = await client.post('https://api.sendgrid.com/v3/mail/send', headers={'Authorization':f'Bearer {key}'}, json=payload)
    return {'status':'validated' if res.status_code==200 else 'rejected', 'sandbox':True, 'provider_status':res.status_code}
