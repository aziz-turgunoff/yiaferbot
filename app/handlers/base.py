"""
Base handlers module providing common functionality for all handlers.
"""

import logging
from aiogram import Router
from aiogram.types import Message, CallbackQuery
from typing import Union

# Create router for handlers
router = Router()

# Configure logger
logger = logging.getLogger(__name__)

async def handle_error(update: Union[Message, CallbackQuery], error: Exception, handler_name: str):
    """Handle errors in handlers with proper logging and user feedback."""
    try:
        logger.error(f"Error in {handler_name}: {error}", exc_info=True)
        
        # Try to send error message to user
        if isinstance(update, Message):
            await update.answer("❌ Xatolik yuz berdi. Iltimos, keyinroq urinib ko'ring.")
        elif isinstance(update, CallbackQuery):
            await update.answer("❌ Xatolik yuz berdi. Iltimos, keyinroq urinib ko'ring.", show_alert=True)
            
    except Exception as e:
        logger.error(f"Failed to send error message: {e}")

def sanitize_user_input(text: str, max_length: int = 100) -> str:
    """Sanitize user input text."""
    if not text:
        return ""
    
    # Remove extra whitespace
    sanitized = " ".join(text.split())
    
    # Truncate if too long
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length]
    
    return sanitized
