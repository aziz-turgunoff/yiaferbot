"""
Forward post service for handling channel posts with voting buttons.
"""

import logging
from typing import Optional, List, Dict, Any
from telegram import Bot, InlineKeyboardMarkup

try:
    from app.services.keyboards_factory import get_keyboard_factory
    from app.database_functions import (
        get_voting_set_options, get_default_voting_set_id, 
        get_vote_counts, store_post_in_database, is_managed_channel
    )
    from app.config import CHANNEL_ID
except ImportError:
    try:
        from services.keyboards_factory import get_keyboard_factory
        from database_functions import (
            get_voting_set_options, get_default_voting_set_id, 
            get_vote_counts, store_post_in_database, is_managed_channel
        )
        from config import CHANNEL_ID
    except ImportError:
        # Fallback for direct execution
        from keyboards_factory import get_keyboard_factory
        from database_functions import (
            get_voting_set_options, get_default_voting_set_id, 
            get_vote_counts, store_post_in_database, is_managed_channel
        )
        from config import CHANNEL_ID

logger = logging.getLogger(__name__)


async def create_voting_post_keyboard(
    bot: Bot, 
    voting_set_id: int = None, 
    source_message_id: Optional[int] = None
) -> InlineKeyboardMarkup:
    """Create voting keyboard with deeplink buttons"""
    try:
        keyboard_factory = get_keyboard_factory()
        
        # Get voting options
        if voting_set_id:
            voting_options = await get_voting_set_options(voting_set_id)
        else:
            # Use default voting set
            default_set_id = await get_default_voting_set_id()
            voting_options = await get_voting_set_options(default_set_id)
        
        if not voting_options:
            raise ValueError("No voting options available")
        
        # Get current vote counts
        vote_counts = await get_vote_counts()
        
        # Create keyboard using factory
        return keyboard_factory.create_voting_post_keyboard(
            voting_options=voting_options,
            vote_counts=vote_counts,
            bot_username=bot.username,
            source_message_id=source_message_id
        )
        
    except Exception as e:
        logger.error(f"Error creating voting keyboard: {e}")
        raise


async def send_voting_post_to_channel(
    bot: Bot,
    content: str,
    voting_set_id: int = None,
    target_chat_id: Optional[str] = None
) -> Optional[int]:
    """Send post to channel with voting buttons"""
    try:
        # Determine target channel
        chat_id = target_chat_id or CHANNEL_ID
        
        if not chat_id:
            raise ValueError("No target channel specified")
        
        # Create voting keyboard
        keyboard = await create_voting_post_keyboard(bot, voting_set_id)
        
        # Send message to channel
        message = await bot.send_message(
            chat_id=chat_id,
            text=content,
            parse_mode="HTML",
            reply_markup=keyboard
        )
        
        # Store post in database
        post_id = await store_post_in_database(
            message_id=message.message_id,
            channel_id=chat_id,
            voting_set_id=voting_set_id
        )
        
        logger.info(f"Voting post sent to channel {chat_id}, message_id: {message.message_id}")
        return message.message_id
        
    except Exception as e:
        logger.error(f"Error sending voting post: {e}")
        return None


async def add_voting_buttons_to_post(
    bot: Bot,
    channel_id: str,
    message_id: int,
    voting_set_id: int
) -> bool:
    """Add voting buttons to existing channel post"""
    try:
        # Create voting keyboard
        keyboard = await create_voting_post_keyboard(bot, voting_set_id, message_id)
        
        # Edit the existing message to add buttons
        await bot.edit_message_reply_markup(
            chat_id=channel_id,
            message_id=message_id,
            reply_markup=keyboard
        )
        
        logger.info(f"Voting buttons added to post {message_id} in channel {channel_id}")
        return True
        
    except Exception as e:
        logger.error(f"Error adding voting buttons: {e}")
        return False


async def check_channel_subscription(bot: Bot, user_id: int, channel_id: str) -> bool:
    """Check if user is subscribed to channel"""
    try:
        member = await bot.get_chat_member(channel_id, user_id)
        return member.status not in ['left', 'kicked']
    except Exception as e:
        logger.error(f"Error checking subscription: {e}")
        return False


async def is_voting_active() -> bool:
    """Check if voting is currently active"""
    # Implement your voting status logic
    return True


async def has_user_voted(user_id: int) -> bool:
    """Check if user has already voted"""
    # Implement your voting check logic
    return False


async def get_voting_option_data(option_id: int) -> Optional[dict]:
    """Get voting option data by ID"""
    # Implement your database query
    return {'id': option_id, 'name': 'Option Name'}
