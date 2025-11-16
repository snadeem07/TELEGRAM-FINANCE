"""Configuration settings for Telegram Finance Tracker"""
import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    """Application configuration"""

    # Flask
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
    DEBUG = os.getenv('DEBUG', 'False') == 'True'

    # Database
    DATABASE_URL = os.getenv('DATABASE_URL')

    # Telegram
    TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
    TELEGRAM_GROUP_CHAT_ID = os.getenv('TELEGRAM_GROUP_CHAT_ID')

    # Gemini API
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')

    # Webhook
    WEBHOOK_SECRET = os.getenv('WEBHOOK_SECRET')

    # App Engine
    PORT = int(os.getenv('PORT', 8080))

    # Categories (default)
    DEFAULT_CATEGORIES = [
        'Dairy',
        'Vegetables',
        'Fruits',
        'Bakery',
        'Grocery',
        'Meat',
        'Beverages',
        'Snacks',
        'Frozen Foods',
        'Personal Care',
        'Household',
        'Health',
        'Other'
    ]

    # Balance reconciliation tolerance (in AED)
    BALANCE_TOLERANCE = 0.50

    # Auto-categorization confidence threshold
    AUTO_CATEGORY_CONFIDENCE = 0.90

    # Receipt search window (days back)
    RECEIPT_SEARCH_DAYS = 30

    # Duplicate SMS detection window (minutes)
    DUPLICATE_DETECTION_MINUTES = 10

    # Foreign transaction default fee percentage
    DEFAULT_FOREIGN_FEE_PERCENT = 2.5

    @staticmethod
    def validate():
        """Validate required configuration"""
        required = [
            'DATABASE_URL',
            'TELEGRAM_BOT_TOKEN',
            'TELEGRAM_GROUP_CHAT_ID',
            'GEMINI_API_KEY',
            'WEBHOOK_SECRET'
        ]

        missing = []
        for key in required:
            if not os.getenv(key):
                missing.append(key)

        if missing:
            raise ValueError(f"Missing required environment variables: {', '.join(missing)}")

        return True
