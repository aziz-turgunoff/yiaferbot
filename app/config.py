"""
Configuration constants for the Telegram Voting Bot.
"""

# Voting messages
VOTING_ENDED_MESSAGE = "❌ Ovoz berish to'xtatilgan!"
VOTING_SUCCESS_TEMPLATE = "✅ Sizning ovozingiz **{option}** uchun qayd etildi!"

# Channel configuration
CHANNEL_ID = None  # Will be set from environment or database

# Default settings
DEFAULT_CODE_TTL_MINUTES = 10
DEFAULT_MAX_CODE_ATTEMPTS = 5
DEFAULT_RATE_LIMIT_WINDOW_MINUTES = 10

# Bot settings
BOT_USERNAME = None  # Will be set from environment
WEBHOOK_URL = None  # Will be set from environment
WEBHOOK_PORT = 8443

# Database settings
DATABASE_URL = "sqlite:///./voting_bot.db"

# Logging settings
LOG_LEVEL = "INFO"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
