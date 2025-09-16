"""
Base admin handlers and common functionality.
"""

import logging
from typing import Optional
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler

try:
    from ...models import User, Post, VoteButton, Vote, Channel, VotingSet
    from ...utils import is_admin, require_role
    from ...db import get_db_session
    from ...settings import BOT_USERNAME
except ImportError:
    from models import User, Post, VoteButton, Vote, Channel, VotingSet
    from utils import is_admin, require_role
    from db import get_db_session
    from settings import BOT_USERNAME

logger = logging.getLogger(__name__)

# Conversation states
SELECTING_CHANNEL = 1
SENDING_CONTENT = 2
ADDING_BUTTONS = 3
CONFIRMING = 4
SCHEDULING = 5
FORWARDING_POST = 6
FORWARD_ADDING_BUTTONS = 7
FORWARD_CONFIRMING = 8

# Voting set creation states
CREATING_VOTING_SET = 10
SETTING_VOTING_SET_NAME = 11
SETTING_VOTING_SET_BUTTONS = 12


async def _reply_text(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, **kwargs):
    """Universal reply method that works with both messages and callback queries."""
    try:
        if hasattr(update, 'message') and update.message:
            return await update.message.reply_text(text, **kwargs)
        elif hasattr(update, 'callback_query') and update.callback_query:
            try:
                await update.callback_query.answer()
                return await update.callback_query.edit_message_text(text, **kwargs)
            except Exception:
                # If edit fails, send new message
                chat_id = update.callback_query.message.chat.id
                return await context.bot.send_message(chat_id=chat_id, text=text, **kwargs)
        else:
            logger.warning("No message or callback query found in update")
            return None
    except Exception as e:
        logger.error(f"Error in _reply_text: {e}")
        return None


async def admin_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle admin cancel callback."""
    try:
        query = update.callback_query
        await query.answer()
        
        # Clear any stored data
        if 'post_data' in context.user_data:
            del context.user_data['post_data']
        if 'voting_set_data' in context.user_data:
            del context.user_data['voting_set_data']
        if 'voting_set_state' in context.user_data:
            del context.user_data['voting_set_state']
        
        await query.edit_message_text(
            "❌ **Operation Cancelled**\n\nUse /admin to access the admin panel.",
            parse_mode='Markdown'
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Error in admin cancel callback: {e}")
        return ConversationHandler.END


async def general_cancel_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """General cancel handler for conversations."""
    try:
        # Clear any stored data
        if 'post_data' in context.user_data:
            del context.user_data['post_data']
        if 'voting_set_data' in context.user_data:
            del context.user_data['voting_set_data']
        if 'voting_set_state' in context.user_data:
            del context.user_data['voting_set_state']
        
        await _reply_text(
            update, context,
            "❌ **Operation Cancelled**\n\nUse /admin to access the admin panel.",
            parse_mode='Markdown'
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Error in general cancel handler: {e}")
        return ConversationHandler.END


# Main callback handlers for different sections
async def admin_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle main admin panel callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data == "admin:create_post":
            from .post_management import create_post_command
            await create_post_command(update, context)
        elif data == "admin:add_voting":
            # Start add voting flow when admin taps the button
            try:
                from .post_management import start_add_voting
            except ImportError:
                from post_management import start_add_voting
            await start_add_voting(update, context)
        elif data == "admin:stats":
            from .statistics import stats_command
            await stats_command(update, context)
        elif data == "admin:settings":
            from .settings import settings_command
            await settings_command(update, context)
        elif data == "admin:security":
            from .security import security_monitor_command
            await security_monitor_command(update, context)
        elif data == "admin:voting_sets":
            from .voting_sets import voting_sets_callback_handler
            # Create a new context with the expected data format
            context.user_data['voting_sets_action'] = 'list'
            await voting_sets_callback_handler(update, context)
        elif data == "admin:stop_voting":
            from .voting_control import stop_voting_command
            await stop_voting_command(update, context)
        elif data == "admin:restart_voting":
            from .voting_control import restart_voting_command
            await restart_voting_command(update, context)
        elif data == "admin:update_counts":
            from .voting_control import update_counts_command
            await update_counts_command(update, context)
        elif data == "admin:cancel":
            await admin_cancel_callback(update, context)
        elif data == "admin:back":
            from .post_management import admin_command
            await admin_command(update, context)
        elif data == "admin:posts":
            from .post_management import manage_posts_command
            await manage_posts_command(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in admin callback handler: {e}")
        await query.answer("❌ An error occurred")


async def stats_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle statistics callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data.startswith("stats:"):
            from .statistics import stats_callback_handler as stats_handler
            await stats_handler(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in stats callback handler: {e}")
        await query.answer("❌ An error occurred")


async def settings_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle settings callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data.startswith("settings:"):
            from .settings import settings_callback_handler as settings_handler
            await settings_handler(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in settings callback handler: {e}")
        await query.answer("❌ An error occurred")


async def security_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle security callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data.startswith("security:"):
            from .security import security_callback_handler as security_handler
            await security_handler(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in security callback handler: {e}")
        await query.answer("❌ An error occurred")


async def voting_control_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle voting control callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data.startswith("stop_voting:"):
            from .voting_control import stop_voting_callback_handler
            await stop_voting_callback_handler(update, context)
        elif data.startswith("restart_voting:"):
            from .voting_control import restart_voting_callback_handler
            await restart_voting_callback_handler(update, context)
        elif data.startswith("update_counts:"):
            from .voting_control import update_counts_callback_handler
            await update_counts_callback_handler(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in voting control callback handler: {e}")
        await query.answer("❌ An error occurred")


async def post_management_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle post management callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data.startswith("channel:"):
            from .post_management import channel_selected
            await channel_selected(update, context)
        elif data.startswith("post:"):
            from .post_management import post_selected
            await post_selected(update, context)
        elif data.startswith("manage_posts:"):
            from .post_management import manage_posts_callback_handler
            await manage_posts_callback_handler(update, context)
        elif data.startswith("send_now:"):
            from .post_management import send_post_now
            post_id = int(data.split(":")[2])
            await send_post_now(update, context, post_id)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in post management callback handler: {e}")
        await query.answer("❌ An error occurred")


async def voting_sets_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle voting sets callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data.startswith("voting_sets:"):
            from .voting_sets import voting_sets_callback_handler as vs_handler
            await vs_handler(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in voting sets callback handler: {e}")
        await query.answer("❌ An error occurred")


# Helper functions
def get_user_by_telegram_id(telegram_id: int) -> Optional[User]:
    """Get user by Telegram ID."""
    try:
        with get_db_session() as db:
            return db.query(User).filter(User.telegram_id == telegram_id).first()
    except Exception as e:
        logger.error(f"Error getting user by telegram ID {telegram_id}: {e}")
        return None


def get_channel_by_id(channel_id: int) -> Optional[Channel]:
    """Get channel by ID."""
    try:
        with get_db_session() as db:
            return db.query(Channel).filter(Channel.id == channel_id).first()
    except Exception as e:
        logger.error(f"Error getting channel by ID {channel_id}: {e}")
        return None


def get_post_by_id(post_id: int) -> Optional[Post]:
    """Get post by ID."""
    try:
        with get_db_session() as db:
            return db.query(Post).filter(Post.id == post_id).first()
    except Exception as e:
        logger.error(f"Error getting post by ID {post_id}: {e}")
        return None


def get_voting_set_by_id(voting_set_id: int) -> Optional[VotingSet]:
    """Get voting set by ID."""
    try:
        with get_db_session() as db:
            return db.query(VotingSet).filter(VotingSet.id == voting_set_id).first()
    except Exception as e:
        logger.error(f"Error getting voting set by ID {voting_set_id}: {e}")
        return None


def format_user_info(user: User) -> str:
    """Format user information for display."""
    try:
        username = f"@{user.username}" if user.username else "No username"
        role_emoji = {
            "user": "👤",
            "admin": "🔧",
            "superadmin": "👑"
        }.get(user.role, "❓")
        
        return f"{role_emoji} {user.first_name} {user.last_name or ''} ({username})"
    except Exception as e:
        logger.error(f"Error formatting user info: {e}")
        return "Unknown User"


def format_channel_info(channel: Channel) -> str:
    """Format channel information for display."""
    try:
        status_emoji = "✅" if channel.is_active else "❌"
        username = f"@{channel.username}" if channel.username else "No username"
        
        return f"{status_emoji} {channel.title} ({username})"
    except Exception as e:
        logger.error(f"Error formatting channel info: {e}")
        return "Unknown Channel"


def format_post_info(post: Post) -> str:
    """Format post information for display."""
    try:
        status_emoji = "✅" if post.is_sent else "⏳"
        voting_emoji = "🗳️" if post.voting_allowed else "🚫"
        
        return f"{status_emoji} {voting_emoji} {post.title[:50]}{'...' if len(post.title) > 50 else ''}"
    except Exception as e:
        logger.error(f"Error formatting post info: {e}")
        return "Unknown Post"


def create_back_button(callback_data: str = "admin:back") -> InlineKeyboardButton:
    """Create a standard back button."""
    return InlineKeyboardButton("🔙 Back", callback_data=callback_data)


def create_cancel_button(callback_data: str = "admin:cancel") -> InlineKeyboardButton:
    """Create a standard cancel button."""
    return InlineKeyboardButton("❌ Cancel", callback_data=callback_data)


def create_confirm_button(callback_data: str = "confirm:yes") -> InlineKeyboardButton:
    """Create a standard confirm button."""
    return InlineKeyboardButton("✅ Confirm", callback_data=callback_data)


def create_deny_button(callback_data: str = "confirm:no") -> InlineKeyboardButton:
    """Create a standard deny button."""
    return InlineKeyboardButton("❌ Deny", callback_data=callback_data)


def log_admin_action(user_id: int, action: str, details: str = "") -> None:
    """Log admin actions for audit purposes."""
    try:
        user = get_user_by_telegram_id(user_id)
        user_info = format_user_info(user) if user else f"Unknown User {user_id}"
        
        log_message = f"Admin action: {user_info} - {action}"
        if details:
            log_message += f" - {details}"
        
        logger.info(log_message)
    except Exception as e:
        logger.error(f"Error logging admin action: {e}")


def validate_telegram_id(telegram_id: any) -> bool:
    """Validate if a value is a valid Telegram user ID."""
    try:
        user_id = int(telegram_id)
        return user_id > 0 and len(str(user_id)) >= 9
    except (ValueError, TypeError):
        return False


def sanitize_text(text: str, max_length: int = 1000) -> str:
    """Sanitize text input for safe display."""
    if not text:
        return ""
    
    # Remove or escape potentially dangerous characters
    text = text.replace("<", "&lt;").replace(">", "&gt;")
    text = text.replace("&", "&amp;")
    
    # Limit length
    if len(text) > max_length:
        text = text[:max_length-3] + "..."
    
    return text


def format_timestamp(timestamp) -> str:
    """Format a timestamp into a human-readable relative time string."""
    if not timestamp:
        return "Unknown time"
    
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    diff = now - timestamp
    
    if diff.days > 0:
        return f"{diff.days} day{'s' if diff.days != 1 else ''} ago"
    elif diff.seconds > 3600:
        hours = diff.seconds // 3600
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    elif diff.seconds > 60:
        minutes = diff.seconds // 60
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    else:
        return "Just now"
