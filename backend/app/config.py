import os

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./campaignflow.db')
if DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql+psycopg://', 1)
elif DATABASE_URL.startswith('postgresql://'):
    DATABASE_URL = DATABASE_URL.replace('postgresql://', 'postgresql+psycopg://', 1)
ADMIN_TOKEN = os.getenv('ADMIN_TOKEN', 'local-demo-change-me')
CORS_ORIGINS = [x.strip() for x in os.getenv('CORS_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',') if x.strip()]
TASK_MODE = os.getenv('TASK_MODE', 'inline')
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
KAFKA_BOOTSTRAP = os.getenv('KAFKA_BOOTSTRAP', '')
AI_API_KEY = os.getenv('AI_API_KEY', '')
AI_BASE_URL = os.getenv('AI_BASE_URL', 'https://api.openai.com/v1')
AI_MODEL = os.getenv('AI_MODEL', 'gpt-4.1-mini')
if os.getenv('RENDER') and ADMIN_TOKEN == 'local-demo-change-me':
    raise RuntimeError('Set a private ADMIN_TOKEN on Render')
