"""
ICT SNIPER BOT — Configuration
"""
import os

# Telegram
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

# Anthropic
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-6")

# Twelve Data
TWELVE_DATA_API_KEY = os.getenv("TWELVE_DATA_API_KEY", "")

# Redis
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# Limites
MAX_SIGNALS_PER_DAY = 10
RISK_PERCENT = 0.10  # 10% du capital

# Instruments
INSTRUMENTS = {
    "XAUUSD": {
        "name": "Gold",
        "contract_size": 100,
        "emoji": "\U0001F947",
        "accent": "#D4AF37",
        "tag": "GOLD",
        "decimals": 2,
    },
    "BTCUSD": {
        "name": "Bitcoin",
        "contract_size": 1,
        "emoji": "\U000020BF",
        "accent": "#F7931A",
        "tag": "BTC",
        "decimals": 2,
    },
}
