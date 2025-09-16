"""
Configuration settings for the Telegram Voting Bot.
"""
import os
from typing import List, Optional
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables from .env file
load_dotenv()

# Bot Configuration
BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
# For testing purposes, allow empty token but warn
if not BOT_TOKEN:
    print("WARNING: BOT_TOKEN not set. Bot will not function properly.")
    print("Please set BOT_TOKEN in your .env file.")

# Admin Configuration
ADMIN_IDS: List[int] = [
    int(admin_id.strip()) 
    for admin_id in os.getenv("ADMIN_IDS", "").split(",") 
    if admin_id.strip()
]

SUPERADMIN_IDS: List[int] = [
    int(admin_id.strip()) 
    for admin_id in os.getenv("SUPERADMIN_IDS", "").split(",") 
    if admin_id.strip()
]

# Channel Configuration
CHANNELS: List[str] = [
    channel.strip() 
    for channel in os.getenv("CHANNELS", "").split(",") 
    if channel.strip()
]

# Database Configuration
# Resolve default DB path relative to this file to avoid CWD issues
_APP_DIR = Path(__file__).resolve().parent
_DEFAULT_DB_PATH = (_APP_DIR / "voting_bot.db").as_posix()

_ENV_DATABASE_URL = os.getenv("DATABASE_URL")
if _ENV_DATABASE_URL:
    # If an env value is provided and it's a SQLite URL with a relative path,
    # normalize it to live under the app directory to avoid CWD surprises.
    if _ENV_DATABASE_URL.startswith("sqlite///"):
        # Handle accidental missing colon in scheme (sqlite///file.db)
        _ENV_DATABASE_URL = _ENV_DATABASE_URL.replace("sqlite///", "sqlite:///", 1)
    if _ENV_DATABASE_URL.startswith("sqlite:///"):
        _raw_path = _ENV_DATABASE_URL[len("sqlite///"):]
        _raw_path = _ENV_DATABASE_URL[len("sqlite:///"):]
        _path_obj = Path(_raw_path)
        if not _path_obj.is_absolute():
            _normalized = (_APP_DIR / _path_obj).as_posix()
            DATABASE_URL: str = f"sqlite:///{_normalized}"
        else:
            DATABASE_URL: str = _ENV_DATABASE_URL
    else:
        # Non-sqlite URLs are used as-is
        DATABASE_URL: str = _ENV_DATABASE_URL
else:
    DATABASE_URL: str = f"sqlite:///{_DEFAULT_DB_PATH}"

# Scheduler Configuration


# Bot Settings
BOT_USERNAME: Optional[str] = os.getenv("BOT_USERNAME")
WEBHOOK_URL: Optional[str] = os.getenv("WEBHOOK_URL")
WEBHOOK_PORT: int = int(os.getenv("WEBHOOK_PORT", "8443"))

# Logging Configuration
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

# Simple logging options - just set one to control terminal output
LOG_TERMINAL_OUTPUT: str = os.getenv("LOG_TERMINAL_OUTPUT", "QUIET")  # QUIET, NORMAL, VERBOSE

# Log file paths
LOG_FILE: str = os.getenv("LOG_FILE", "logs/bot.log")
LOG_HTTP_FILE: str = os.getenv("LOG_HTTP_FILE", "logs/http.log")

# Security Configuration
DEFAULT_CODE_TTL_MINUTES: int = int(os.getenv("DEFAULT_CODE_TTL_MINUTES", "10"))
DEFAULT_MAX_CODE_ATTEMPTS: int = int(os.getenv("DEFAULT_MAX_CODE_ATTEMPTS", "5"))
DEFAULT_RATE_LIMIT_WINDOW_MINUTES: int = int(os.getenv("DEFAULT_RATE_LIMIT_WINDOW_MINUTES", "10"))

# Voting Configuration
DEFAULT_VOTING_BUTTONS: List[str] = ["Yes", "No"]
DEFAULT_PARSE_MODE: str = "HTML"
DEFAULT_DISABLE_WEB_PREVIEW: bool = False
DEFAULT_DISABLE_NOTIFICATION: bool = False

# Export Configuration
CSV_ENCODING: str = "utf-8"
CSV_DELIMITER: str = ","

# Validation
if not ADMIN_IDS and not SUPERADMIN_IDS:
    print("WARNING: No admin or superadmin IDs configured.")
    print("Please set ADMIN_IDS or SUPERADMIN_IDS in your .env file.")
