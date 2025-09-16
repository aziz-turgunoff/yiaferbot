"""
Main entry point for the Telegram Voting Bot.

This module provides a simple way to run the bot from the app directory.
"""

import sys
import os

# Add the parent directory to the path so we can import the bot
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot import main

if __name__ == "__main__":
    main()
