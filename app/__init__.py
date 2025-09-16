"""
Telegram Voting Bot Package

This package contains the main application modules for the Telegram Voting Bot.
"""

__version__ = "1.0.0"
__author__ = "Telegram Voting Bot Team"
__description__ = "A comprehensive Telegram bot for creating and managing voting polls"

# Import main components for easy access
from .bot import VotingBot
from .settings import *
from .models import *
from .db import *
from .utils import *

__all__ = [
    'VotingBot',
    # Add other exports as needed
]
