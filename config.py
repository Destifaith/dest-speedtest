import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # API Configuration
    API_TITLE = "Advanced SpeedTest API"
    API_VERSION = "2.0"
    API_DESCRIPTION = "Comprehensive internet speed testing with advanced features"
    
    # Security
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-key-change-in-production')
    RATE_LIMIT_DEFAULT = os.getenv('RATE_LIMIT', '100 per minute')
    
    # Database (for production)
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL', 'sqlite:///speedtest.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Redis (for caching and Celery)
    REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
    
    # Celery
    CELERY_BROKER_URL = REDIS_URL
    CELERY_RESULT_BACKEND = REDIS_URL
    
    # Speedtest Configuration
    SPEEDTEST_TIMEOUT = 30
    MAX_HISTORY_SIZE = 1000
    DEFAULT_TEST_SERVERS = 5
    
    # Monitoring
    ENABLE_METRICS = os.getenv('ENABLE_METRICS', 'True').lower() == 'true'
    METRICS_PORT = 9090
    
    # Development
    DEBUG = os.getenv('DEBUG', 'False').lower() == 'true'
    TESTING = os.getenv('TESTING', 'False').lower() == 'true'