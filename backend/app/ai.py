import httpx
from .config import AI_API_KEY, AI_BASE_URL, AI_MODEL

async def generate_copy(data):
    if AI_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=25) as client:
                response = await client.post(AI_BASE_URL.rstrip('/')+'/chat/completions', headers={'Authorization':'Bearer '+AI_API_KEY}, json={'model':AI_MODEL,'messages':[{'role':'system','content':'Write a concise marketing email body only. Do not invent claims, urgency, or discounts. Use {{name}} and {{city}} if useful.'},{'role':'user','content':f'Product: {data.product}\nOffer: {data.offer}\nTone: {data.tone}'}]})
                response.raise_for_status()
                body = response.json()['choices'][0]['message']['content']
                if not isinstance(body,str) or not body.strip():
                    raise ValueError('No model text')
                return {'subject_a':f'Discover {data.product}'[:200], 'subject_b':data.offer[:200], 'body':body[:5000], 'source':'llm'}
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            source = 'template_fallback'
    else:
        source = 'template'
    return {'subject_a':f'Discover {data.product}'[:200], 'subject_b':f'Explore: {data.offer}'[:200], 'body':f'Explore {data.product}, {{'+'{name}}.\n\n'+f'Our offer: {data.offer}.\n\nLearn more if this is relevant to your needs.', 'source':source}
