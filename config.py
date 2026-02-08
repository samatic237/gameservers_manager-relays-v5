import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
INSTANCE_PATH = BASE_DIR / 'instance'
class Config:
    ARDUINO_IP = "127.0.0.1"  # Замените на реальный IP Arduino
    ARDUINO_URL = f"http://{ARDUINO_IP}"
    SECRET_KEY ='x'
    ADMIN_PASSWORD ='1234'
    PORT=5000
    DATABASE_PATH = INSTANCE_PATH / 'servers.db'
    SCHEMA_PATH = BASE_DIR / 'schema.sql'
    REGISTRATION_LIMITS = {
        'MAX_REQUESTS_PER_DAY': 200,  # Макс. заявок в сутки
        'MIN_SECONDS_BETWEEN': 60   # секунд между заявками
    }
    POSTS_FOLDER = INSTANCE_PATH / 'posts'
    BLOG_POSTS_PER_PAGE = 20