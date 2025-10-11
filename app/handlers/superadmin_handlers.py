"""
Superadmin handlers for the Telegram Voting Bot.

This module handles all superadmin-facing interactions including:
- Channel management (add, list, remove)
- System-wide operations
- Bot configuration
"""
import logging
import re
import html
from datetime import datetime
from typing import Dict, Any, Optional
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler
from telegram.error import TelegramError
try:
    from telegram.constants import ChatType  # PTB v20+
except Exception:
    ChatType = None  # Fallback for older PTB versions

try:
    from ..models import User, Channel, Settings
    from ..utils import is_admin, is_superadmin, require_role
    from ..db import get_db_session
except ImportError:
    from models import User, Channel, Settings
    from utils import is_admin, is_superadmin, require_role
    from db import get_db_session

logger = logging.getLogger(__name__)

# Conversation states for channel addition
ENTERING_CHANNEL = 1
CONFIRMING_CHANNEL = 2
SELECTING_PURPOSE = 3

# Conversation states for superadmin broadcast
BROADCAST_WAITING_MESSAGE = 10
BROADCAST_CONFIRMING = 11
BROADCAST_WAITING_BUTTONS = 12


# Import keyboard factory safely for different package layouts
try:
    from ..services.keyboards_factory import get_keyboard_factory
except Exception:
    try:
        from services.keyboards_factory import get_keyboard_factory
    except Exception:
        get_keyboard_factory = None


# Helper to determine if a chat is a channel across PTB versions
def _is_channel(chat: Any) -> bool:
    chat_type = getattr(chat, 'type', None)
    if ChatType is not None and chat_type is not None:
        try:
            return chat_type == ChatType.CHANNEL
        except Exception:
            pass
    return str(chat_type).lower() == 'channel'


# Escape dynamic values for Telegram Markdown (legacy) to avoid parse errors
def _escape_md(value: Optional[str]) -> str:
    if not value:
        return ""
    # Escape only characters that break legacy Markdown: _, *, `, [, ]
    return (
        value.replace("_", "\\_")
             .replace("*", "\\*")
             .replace("`", "\\`")
             .replace("[", "\\[")
             .replace("]", "\\]")
    )


# Escape dynamic values for Telegram HTML to avoid parse errors
def _escape_html(value: Optional[str]) -> str:
    return html.escape(value or "")


# Helper function for replying
async def _reply_text(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str,
                      parse_mode: Optional[str] = None,
                      reply_markup: Optional[InlineKeyboardMarkup] = None):
    """Helper to reply in both message and callback contexts."""
    try:
        if getattr(update, 'message', None):
            return await update.message.reply_text(text, parse_mode=parse_mode, reply_markup=reply_markup)
        elif getattr(update, 'callback_query', None):
            # Try to edit callback message if possible, otherwise send a new message
            try:
                await update.callback_query.answer()
                return await update.callback_query.edit_message_text(text, parse_mode=parse_mode, reply_markup=reply_markup)
            except Exception:
                chat_id = update.callback_query.message.chat.id
                return await context.bot.send_message(chat_id=chat_id, text=text, parse_mode=parse_mode, reply_markup=reply_markup)
    except Exception as e:
        logger.error(f"Failed to send reply: {e}")
        try:
            if getattr(update, 'callback_query', None):
                await update.callback_query.answer("⚠️ Error sending message", show_alert=True)
        except Exception:
            pass


@require_role("superadmin")
async def superadmin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle the /superadmin command.
    
    Shows the superadmin panel with available superadmin functions.
    
    Args:
        update: The update containing the command
        context: The context containing bot data
    """
    try:
        user = update.effective_user
        if not user:
            logger.warning("No effective user in superadmin command")
            return
        
        logger.info(f"Superadmin command called by user {user.id} ({user.username})")
        
        # Check if user is superadmin
        logger.info(f"Checking superadmin status for user {user.id}")
        is_super = is_superadmin(user.id)
        logger.info(f"User {user.id} superadmin status: {is_super}")
        
        if not is_super:
            # Handle both message and callback query
            if update.message:
                await update.message.reply_text(
                    "⚠️ You don't have permission to access the superadmin panel."
                )
            elif update.callback_query:
                await update.callback_query.answer("⚠️ You don't have permission to access the superadmin panel.")
            return
        
        # Create superadmin panel keyboard using factory (if available)
        keyboard = None
        if get_keyboard_factory:
            keyboard = get_keyboard_factory().create_superadmin_menu_keyboard()
        
        # Handle both message and callback query
        text = (
            "<b>🔑 Superadmin Panel</b>\n\n"
            "Welcome to the superadmin panel. Choose an option:"
        )
        
        if update.message:
            await update.message.reply_text(
                text,
                parse_mode='HTML',
                reply_markup=keyboard
            )
        elif update.callback_query:
            await update.callback_query.answer()
            await update.callback_query.edit_message_text(
                text,
                parse_mode='HTML',
                reply_markup=keyboard
            )
        
    except Exception as e:
        logger.error(f"Error in superadmin command: {e}")
        # Handle both message and callback query
        if update.message:
            await update.message.reply_text(
                "⚠️ An error occurred. Please try again later."
            )
        elif update.callback_query:
            await update.callback_query.answer("⚠️ An error occurred. Please try again later.")


@require_role("superadmin")
async def add_channel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handle the /add_channel command.
    
    Initiates the channel addition conversation.
    
    Args:
        update: The update containing the command
        context: The context containing bot data
    
    Returns:
        int: Conversation state
    """
    try:
        logger.info(f"Add channel command initiated by user {update.effective_user.id}")
        
        # Clear any existing conversation data
        context.user_data.clear()
        logger.info("Context data cleared")
        
        # Check bot permissions
        try:
            bot_info = await context.bot.get_me()
            logger.info(f"Bot info: @{bot_info.username} (ID: {bot_info.id})")
        except Exception as e:
            logger.error(f"Failed to get bot info: {e}")
        
        text = (
            "📢 **Add Channel**\n\n"
            "Please forward a message from the channel you want to add,\n"
            "or send the channel username (e.g., @channelname).\n\n"
            "**Note:** The bot must be a member of the channel to add it.\n\n"
            "Send /cancel to cancel."
        )
        
        # Handle both message and callback query
        if update.message:
            logger.info("Sending add channel message via message")
            await update.message.reply_text(text, parse_mode='Markdown')
        elif update.callback_query:
            logger.info("Sending add channel message via callback query")
            await update.callback_query.answer()
            await update.callback_query.edit_message_text(text, parse_mode='Markdown')
        
        logger.info("Add channel command completed, returning ENTERING_CHANNEL state")
        return ENTERING_CHANNEL
        
    except Exception as e:
        logger.error(f"Error in add channel command: {e}")
        await _reply_text(update, context, "An error occurred. Please try again later.")
        return ConversationHandler.END


async def channel_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handle channel information reception.
    
    Args:
        update: The update containing the message
        context: The context containing bot data
    
    Returns:
        int: Conversation state
    """
    try:
        message = update.message
        user = update.effective_user
        
        if not user:
            return ConversationHandler.END
        
        # Check if message is forwarded from a channel (PTB v20+ uses forward_origin)
        fwd = getattr(message, 'forward_origin', None)
        fwd_chat = getattr(fwd, 'chat', None) if fwd else None
        if fwd_chat and _is_channel(fwd_chat):
            chat_id = fwd_chat.id
            title = fwd_chat.title
            username = fwd_chat.username
            
            logger.info(f"Processing forwarded channel: {title} (ID: {chat_id}, Username: @{username})")
            
            # Store channel info
            channel_info = {
                'chat_id': chat_id,
                'title': title,
                'username': username
            }
            context.user_data['channel_info'] = channel_info
            logger.info(f"Stored forwarded channel info: {channel_info}")
            
            # Show confirmation
            keyboard = [
                [
                    InlineKeyboardButton("Confirm", callback_data="confirm"),
                    InlineKeyboardButton("Cancel", callback_data="cancel")
                ]
            ]
            
            confirmation_text = (
                "<b>Channel Confirmation</b>\n\n"
                f"<b>Channel:</b> {_escape_html(title)}\n"
                f"<b>Username:</b> @{_escape_html(username) if username else 'Private channel'}\n"
                f"<b>Chat ID:</b> {chat_id}\n\n"
                "Confirm to add this channel?"
            )
            
            logger.info(f"Sending confirmation message for forwarded channel: {title}")
            await message.reply_text(
                confirmation_text,
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            logger.info("Forwarded channel confirmation message sent successfully")
            
            return CONFIRMING_CHANNEL
            
        # Check if message contains channel username
        text = message.text.strip()
        if text.startswith('@'):
            username = text[1:]  # Remove @ symbol
            logger.info(f"Processing channel username: @{username}")
            
            try:
                # Try to get chat information
                logger.info(f"Attempting to get chat info for @{username}")
                
                # First check if the bot can access the channel
                try:
                    # Add timeout to prevent hanging
                    import asyncio
                    chat = await asyncio.wait_for(
                        context.bot.get_chat(f"@{username}"),
                        timeout=10.0  # 10 second timeout
                    )
                    logger.info(f"Successfully got chat info: {chat.type} - {chat.title}")
                except asyncio.TimeoutError:
                    logger.error(f"Timeout getting chat info for @{username}")
                    await message.reply_text(
                        f"⏰ **Request Timeout**\n\n"
                        f"The request to get information about @{username} timed out.\n\n"
                        f"This could mean:\n"
                        f"• The channel is very slow to respond\n"
                        f"• Network issues\n"
                        f"• The channel might be overloaded\n\n"
                        f"Please try again in a few moments."
                    )
                    return ENTERING_CHANNEL
                except TelegramError as access_error:
                    if "Forbidden" in str(access_error) or "bot was blocked" in str(access_error).lower():
                        logger.error(f"Bot cannot access channel @{username}: {access_error}")
                        await message.reply_text(
                            f"❌ **Access Denied**\n\n"
                            f"The bot cannot access the channel @{username}.\n\n"
                            f"This usually means:\n"
                            f"• The bot is not a member of the channel\n"
                            f"• The channel is private and the bot wasn't invited\n"
                            f"• The bot was blocked by the channel\n\n"
                            f"**Solution:** Add the bot to the channel as an admin or member first."
                        )
                        return ENTERING_CHANNEL
                    else:
                        raise access_error
                
                if _is_channel(chat):
                    # Store channel info
                    channel_info = {
                        'chat_id': chat.id,
                        'title': chat.title,
                        'username': chat.username
                    }
                    context.user_data['channel_info'] = channel_info
                    logger.info(f"Stored channel info: {channel_info}")
                    
                    # Show confirmation
                    keyboard = [
                        [
                            InlineKeyboardButton("Confirm", callback_data="confirm"),
                            InlineKeyboardButton("Cancel", callback_data="cancel")
                        ]
                    ]
                    
                    confirmation_text = (
                        "<b>Channel Confirmation</b>\n\n"
                        f"<b>Channel:</b> {_escape_html(chat.title)}\n"
                        f"<b>Username:</b> @{_escape_html(chat.username) if chat.username else 'Private channel'}\n"
                        f"<b>Chat ID:</b> {chat.id}\n\n"
                        "Confirm to add this channel?"
                    )
                    
                    logger.info(f"Sending confirmation message for channel: {chat.title}")
                    await message.reply_text(
                        confirmation_text,
                        parse_mode='HTML',
                        reply_markup=InlineKeyboardMarkup(keyboard)
                    )
                    logger.info("Confirmation message sent successfully")
                    
                    return CONFIRMING_CHANNEL
                else:
                    logger.warning(f"Username @{username} is not a channel, type: {chat.type}")
                    await message.reply_text(
                        "The provided username is not a channel. Please forward a message from a channel or provide a valid channel username."
                    )
                    return ENTERING_CHANNEL
                    
            except TelegramError as e:
                logger.error(f"TelegramError getting chat info for @{username}: {e}")
                await message.reply_text(
                    f"Could not find channel with username @{username}. Please check the username and try again.\n\n"
                    f"Error: {str(e)}"
                )
                return ENTERING_CHANNEL
            except Exception as e:
                logger.error(f"Unexpected error getting chat info for @{username}: {e}")
                await message.reply_text(
                    f"An unexpected error occurred while processing @{username}. Please try again.\n\n"
                    f"Error: {str(e)}"
                )
                return ENTERING_CHANNEL
        else:
            await message.reply_text(
                "Please forward a message from a channel or send a channel username (e.g., @channelname)."
            )
            return ENTERING_CHANNEL
        
    except Exception as e:
        logger.error(f"Error in channel received: {e}", exc_info=True)
        try:
            await update.message.reply_text(
                f"An error occurred while processing the channel information. Please try again later.\n\n"
                f"Error details: {str(e)}"
            )
        except Exception as reply_error:
            logger.error(f"Failed to send error message to user: {reply_error}")
        return ConversationHandler.END


async def channel_confirmed(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handle channel confirmation.
    
    Args:
        update: The update containing the callback query
        context: The context containing bot data
    
    Returns:
        int: Conversation state
    """
    try:
        query = update.callback_query
        await query.answer()
        
        data = query.data
        
        if data == "confirm":
            # Get channel info from context
            channel_info = context.user_data.get('channel_info')
            if not channel_info:
                await query.edit_message_text("Channel information not found.")
                return ConversationHandler.END
            
            # Show purpose selection
            keyboard = [
                [
                    InlineKeyboardButton("📝 Post Creation Only", callback_data="purpose:post_only"),
                    InlineKeyboardButton("🔔 Subscription Only", callback_data="purpose:sub_only")
                ],
                [
                    InlineKeyboardButton("📝🔔 Both Purposes", callback_data="purpose:both"),
                    InlineKeyboardButton("❌ Cancel", callback_data="cancel")
                ]
            ]
            
            await query.edit_message_text(
                f"<b>Select Channel Purpose</b>\n\n"
                f"<b>Channel:</b> {_escape_html(channel_info['title'])}\n"
                f"<b>Username:</b> @{_escape_html(channel_info['username']) if channel_info.get('username') else 'Private channel'}\n\n"
                f"Choose what this channel will be used for:\n"
                f"• Post Creation Only – For creating and sending posts\n"
                f"• Subscription Only – For subscription verification\n"
                f"• Both Purposes – For both post creation and subscription",
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            
            return SELECTING_PURPOSE
        else:
            await query.edit_message_text("Channel addition cancelled.")
        
        # Clear context data
        context.user_data.clear()
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Error in channel confirmed: {e}")
        await update.callback_query.edit_message_text("An error occurred. Please try again later.")
        return ConversationHandler.END


async def purpose_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Handle channel purpose selection.
    
    Args:
        update: The update containing the callback query
        context: The context containing bot data
    
    Returns:
        int: Conversation state
    """
    try:
        query = update.callback_query
        await query.answer()
        
        data = query.data
        
        if data == "cancel":
            await query.edit_message_text("Channel addition cancelled.")
            context.user_data.clear()
            return ConversationHandler.END
        
        # Get channel info from context
        channel_info = context.user_data.get('channel_info')
        if not channel_info:
            await query.edit_message_text("Channel information not found.")
            return ConversationHandler.END
        
        # Determine purposes based on selection
        if data == "purpose:post_only":
            for_post_creation = True
            for_subscription = False
            purpose_text = "Post Creation Only"
        elif data == "purpose:sub_only":
            for_post_creation = False
            for_subscription = True
            purpose_text = "Subscription Only"
        elif data == "purpose:both":
            for_post_creation = True
            for_subscription = True
            purpose_text = "Both Purposes"
        else:
            await query.edit_message_text("Invalid purpose selection.")
            return ConversationHandler.END
        
        # Add channel to database with selected purposes
        success = await add_channel_to_database(
            channel_info['chat_id'],
            channel_info['title'],
            update.effective_user.id,
            channel_info.get('username'),
            for_post_creation,
            for_subscription
        )
        
        if success:
            await query.edit_message_text(
                f"<b>Channel Added Successfully!</b>\n\n"
                f"<b>Channel:</b> {_escape_html(channel_info['title'])}\n"
                f"<b>Username:</b> @{_escape_html(channel_info['username']) if channel_info.get('username') else 'Private channel'}\n"
                f"<b>Purpose:</b> {_escape_html(purpose_text)}\n\n"
                f"The channel is now configured and ready to use.",
                parse_mode='HTML'
            )
        else:
            await query.edit_message_text(
                "Failed to add channel. The channel might already exist or there was an error."
            )
        
        # Clear context data
        context.user_data.clear()
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Error in purpose selected: {e}")
        await update.callback_query.edit_message_text("An error occurred. Please try again later.")
        return ConversationHandler.END


async def add_channel_to_database(chat_id: int, title: str, added_by: int, username: str = None, 
                                 for_post_creation: bool = True, for_subscription: bool = True) -> bool:
    """
    Add a channel to the database.
    
    Args:
        chat_id: Telegram chat ID of the channel
        title: Title of the channel
        added_by: ID of the user who added the channel
        username: Username of the channel (optional)
        for_post_creation: Whether channel is used for post creation
        for_subscription: Whether channel is used for subscription verification
    
    Returns:
        bool: True if channel was added successfully, False otherwise
    """
    try:
        with get_db_session() as db:
            # Check if channel already exists
            existing_channel = db.query(Channel).filter(Channel.telegram_chat_id == chat_id).first()
            if existing_channel:
                if existing_channel.is_active:
                    logger.warning(f"Channel {chat_id} already exists and is active")
                    return False
                else:
                    # Reactivate existing channel
                    existing_channel.is_active = True
                    existing_channel.title = title
                    existing_channel.username = username
                    # Update purposes if fields exist
                    try:
                        existing_channel.for_post_creation = for_post_creation
                        existing_channel.for_subscription = for_subscription
                    except AttributeError:
                        # Fields don't exist yet, skip
                        pass
                    db.commit()
                    logger.info(f"Reactivated channel {chat_id}")
                    return True
            
            # Create new channel with specified purposes
            channel_data = {
                'telegram_chat_id': chat_id,
                'title': title,
                'username': username,
                'is_active': True,
                'created_by': added_by,
                'created_at': datetime.utcnow()
            }
            
            # Add purpose fields if they exist in the model
            try:
                channel_data['for_post_creation'] = for_post_creation
                channel_data['for_subscription'] = for_subscription
            except AttributeError:
                # Fields don't exist yet, skip
                pass
            
            channel = Channel(**channel_data)
            db.add(channel)
            db.commit()
            
            logger.info(f"Added new channel: {title} (ID: {chat_id})")
            return True
            
    except Exception as e:
        logger.error(f"Error adding channel to database: {e}")
        return False


@require_role("superadmin")
async def list_channels_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle the /list_channels command.
    
    Shows a list of all channels with their status.
    
    Args:
        update: The update containing the command
        context: The context containing bot data
    """
    try:
        with get_db_session() as db:
            channels = db.query(Channel).all()
        
        if not channels:
            keyboard = [[InlineKeyboardButton("Back to Superadmin", callback_data="superadmin:back")]]
            await _reply_text(
                update, context,
                "<b>Channels</b>\n\n"
                "No channels found. Add channels using /add_channel command.",
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            return
        
        # Create channel list with status and purposes (robust to missing/null data)
        keyboard = []
        for channel in channels:
            try:
                status = "Active" if bool(getattr(channel, 'is_active', True)) else "Inactive"
                status_emoji = "✅" if status == "Active" else "❌"

                # Purpose flags
                purposes = []
                if getattr(channel, 'for_post_creation', True):
                    purposes.append("📝")
                if getattr(channel, 'for_subscription', True):
                    purposes.append("🔔")
                purpose_text = "".join(purposes) if purposes else "❌"

                # Safe title
                raw_title = getattr(channel, 'title', None) or f"Channel {getattr(channel, 'id', '')}"
                title = raw_title[:30] + "..." if len(raw_title) > 30 else raw_title

                keyboard.append([
                    InlineKeyboardButton(
                        f"{status_emoji} {title} ({status}) {purpose_text}",
                        callback_data=f"channel_manage:{getattr(channel, 'id', 0)}"
                    )
                ])
            except Exception as e:
                logger.error(f"Error processing channel {getattr(channel, 'id', 'unknown')}: {e}")
                keyboard.append([
                    InlineKeyboardButton(
                        f"❌ {getattr(channel, 'title', 'Channel')[:30]} (Error)",
                        callback_data=f"channel_manage:{getattr(channel, 'id', 0)}"
                    )
                ])
        
        keyboard.extend([
            [InlineKeyboardButton("Add New Channel", callback_data="superadmin:add_channel")],
            [InlineKeyboardButton("Back to Superadmin", callback_data="superadmin:back")]
        ])
        
        await _reply_text(
            update, context,
            "<b>Channels</b>\n\n"
            "Click on a channel to manage its settings:",
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
    except Exception as e:
        logger.error(f"Error in list channels command: {e}")
        await _reply_text(update, context, "An error occurred. Please try again later.")


async def manage_channel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Show channel management options.
    
    Args:
        update: The update containing the callback query
        context: The context containing bot data
    """
    try:
        query = update.callback_query
        await query.answer()
        
        data = query.data
        if not data.startswith("channel_manage:"):
            return
        
        channel_id = int(data.split(":")[1])
        
        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.id == channel_id).first()
            if not channel:
                await query.answer("Channel not found")
                return
            
            # Create management keyboard
            keyboard = [
                [
                    InlineKeyboardButton(
                        f"Toggle Active Status ({'Active' if channel.is_active else 'Inactive'})",
                        callback_data=f"channel_toggle_status:{channel.id}"
                    )
                ],
                [
                    InlineKeyboardButton(
                        f"Post Creation ({'✅' if getattr(channel, 'for_post_creation', True) else '❌'})",
                        callback_data=f"channel_toggle_post:{channel.id}"
                    )
                ],
                [
                    InlineKeyboardButton(
                        f"Subscription ({'✅' if getattr(channel, 'for_subscription', True) else '❌'})",
                        callback_data=f"channel_toggle_sub:{channel.id}"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🗑️ Delete Channel",
                        callback_data=f"channel_delete:{channel.id}"
                    )
                ],
                [
                    InlineKeyboardButton("Back to Channel List", callback_data="superadmin:list_channels")
                ]
            ]
            
            # Show channel details
            purposes = []
            if getattr(channel, 'for_post_creation', True):
                purposes.append("Post Creation")
            if getattr(channel, 'for_subscription', True):
                purposes.append("Subscription")
            purpose_text = ", ".join(purposes) if purposes else "No purposes set"
            
            text = (
                f"<b>Channel Management: {_escape_html(channel.title)}</b>\n\n"
                f"<b>Status:</b> {'Active' if channel.is_active else 'Inactive'}\n"
                f"<b>Username:</b> @{_escape_html(channel.username) if channel.username else 'Private channel'}\n"
                f"<b>Chat ID:</b> {channel.telegram_chat_id}\n"
                f"<b>Purposes:</b> {_escape_html(purpose_text)}\n\n"
                f"Use the buttons below to manage this channel:"
            )
            
            await query.edit_message_text(
                text,
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        
    except Exception as e:
        logger.error(f"Error managing channel: {e}")
        await update.callback_query.answer("An error occurred. Please try again later.")


async def toggle_channel_setting(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Toggle channel settings (status, post creation, subscription).
    
    Args:
        update: The update containing the callback query
        context: The context containing bot data
    """
    try:
        query = update.callback_query
        await query.answer()
        
        data = query.data
        if not any(data.startswith(prefix) for prefix in ["channel_toggle_status:", "channel_toggle_post:", "channel_toggle_sub:"]):
            return
        
        parts = data.split(":")
        action = parts[0].split("_")[-1]  # status, post, or sub
        channel_id = int(parts[1])
        
        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.id == channel_id).first()
            if not channel:
                await query.answer("Channel not found")
                return
            
            # Toggle the appropriate setting
            if action == "status":
                channel.is_active = not channel.is_active
                status = "activated" if channel.is_active else "deactivated"
                await query.answer(f"Channel {status}")
            elif action == "post":
                channel.for_post_creation = not getattr(channel, 'for_post_creation', True)
                status = "enabled" if channel.for_post_creation else "disabled"
                await query.answer(f"Post creation {status}")
            elif action == "sub":
                channel.for_subscription = not getattr(channel, 'for_subscription', True)
                status = "enabled" if channel.for_subscription else "disabled"
                await query.answer(f"Subscription {status}")
            
            db.commit()
            
            # Refresh the channel management view
            await manage_channel(update, context)
        
    except Exception as e:
        logger.error(f"Error toggling channel setting: {e}")
        await update.callback_query.answer("An error occurred. Please try again later.")


@require_role("superadmin")
async def delete_channel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete a channel and cascade related records."""
    try:
        query = update.callback_query
        await query.answer()

        data = query.data
        if not data.startswith("channel_delete:"):
            return

        channel_id = int(data.split(":")[1])

        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.id == channel_id).first()
            if not channel:
                await query.answer("Channel not found", show_alert=True)
                return

            title = channel.title
            db.delete(channel)
            db.commit()

            await query.edit_message_text(
                f"<b>Channel Deleted</b>\n\nRemoved: {html.escape(title)}",
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Back to Channel List", callback_data="superadmin:list_channels")]])
            )

    except Exception as e:
        logger.error(f"Error deleting channel: {e}")
        await update.callback_query.answer("An error occurred. Please try again later.")


@require_role("superadmin")
async def user_management_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle user management command."""
    try:
        with get_db_session() as db:
            total_users = db.query(User).count()
            admin_users = db.query(User).filter(User.role.in_(["admin", "superadmin"]) ).count()
            superadmin_users = db.query(User).filter(User.role == "superadmin").count()
            recent_users = db.query(User).order_by(User.created_at.desc()).limit(5).all()

        keyboard = [
            [InlineKeyboardButton("List All Users", callback_data="users:list_all")],
            [InlineKeyboardButton("List Admins", callback_data="users:list_admins")],
            [InlineKeyboardButton("Promote User", callback_data="users:promote")],
            [InlineKeyboardButton("Demote User", callback_data="users:demote")],
            [InlineKeyboardButton("Back to Superadmin", callback_data="superadmin:back")]
        ]

        recent_text = "\n".join([
            f"• {user.telegram_id} ({user.username or 'No username'})"
            for user in recent_users
        ]) if recent_users else "No users found"

        text = (
            f"<b>User Management</b>\n\n"
            f"<b>Total Users:</b> {total_users}\n"
            f"<b>Admins:</b> {admin_users}\n"
            f"<b>Superadmins:</b> {superadmin_users}\n\n"
            f"<b>Recent Users:</b>\n{html.escape(recent_text)}"
        )

        await _reply_text(
            update, context,
            text,
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in user management command: {e}")
        await _reply_text(update, context, "An error occurred. Please try again later.")


@require_role("superadmin")
async def system_stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle system stats command."""
    try:
        # Import models safely without relative import
        try:
            from models import Post, Vote
        except ImportError:
            try:
                from ..models import Post, Vote
            except ImportError:
                from app.models import Post, Vote
        with get_db_session() as db:
            total_posts = db.query(Post).count()
            sent_posts = db.query(Post).filter(Post.is_sent == True).count()

            total_votes = db.query(Vote).filter(Vote.revoked == False).count()
            total_users = db.query(User).count()
            active_channels = db.query(Channel).filter(Channel.is_active == True).count()
            total_channels = db.query(Channel).count()

        keyboard = [[InlineKeyboardButton("Back to Superadmin", callback_data="superadmin:back")]]

        text = (
            "System Statistics\n\n"
            "Posts:\n"
            f"- Total: {total_posts}\n"
            f"- Sent: {sent_posts}\n"

            "Users & Channels:\n"
            f"- Total Users: {total_users}\n"
            f"- Active Channels: {active_channels}/{total_channels}\n\n"
            "Voting:\n"
            f"- Total Votes: {total_votes}\n"
        )

        await _reply_text(
            update, context,
            text,
            parse_mode=None,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in system stats command: {e}")
        await _reply_text(update, context, "An error occurred. Please try again later.")


async def system_settings_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle system settings command."""
    try:
        keyboard = [
            [InlineKeyboardButton("Database Settings", callback_data="system:database")],

            [InlineKeyboardButton("Security Settings", callback_data="system:security")],
            [InlineKeyboardButton("Logging Settings", callback_data="system:logging")],
            [InlineKeyboardButton("Back to Superadmin", callback_data="superadmin:back")]
        ]
        
        await _reply_text(
            update, context,
            "<b>System Settings</b>\n\n"
            "System-wide configuration options:",
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except Exception as e:
        logger.error(f"Error in system settings command: {e}")
        await _reply_text(update, context, "An error occurred. Please try again later.")


async def bot_config_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle bot configuration command."""
    try:
        keyboard = [
            [InlineKeyboardButton("Webhook Settings", callback_data="bot:webhook")],
            [InlineKeyboardButton("Polling Config", callback_data="bot:polling")],
            [InlineKeyboardButton("Rate Limiting", callback_data="bot:ratelimit")],
            [InlineKeyboardButton("Admin Permissions", callback_data="bot:permissions")],
            [InlineKeyboardButton("Back to Superadmin", callback_data="superadmin:back")]
        ]
        
        await _reply_text(
            update, context,
            "<b>Bot Configuration</b>\n\n"
            "Bot-specific configuration options:",
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except Exception as e:
        logger.error(f"Error in bot config command: {e}")
        await _reply_text(update, context, "An error occurred. Please try again later.")


async def cancel_add_channel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Cancel channel addition.
    
    Args:
        update: The update containing the command or callback query
        context: The context containing bot data
    
    Returns:
        int: Conversation state
    """
    try:
        logger.info(f"Cancel add channel triggered by user {update.effective_user.id}")
        
        # Clear context data
        context.user_data.clear()
        logger.info("Context data cleared in cancel_add_channel")
        
        if update.callback_query:
            await update.callback_query.answer()
            await update.callback_query.edit_message_text("❌ Channel addition cancelled.")
            logger.info("Callback query handled in cancel_add_channel")
        else:
            await update.message.reply_text("❌ Channel addition cancelled.")
            logger.info("Message handled in cancel_add_channel")
        
        logger.info("Cancel add channel completed successfully")
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Error cancelling add channel: {e}")
        # Try to send error message
        try:
            if update.callback_query:
                await update.callback_query.answer("❌ Error cancelling channel addition", show_alert=True)
            else:
                await update.message.reply_text("⚠️ An error occurred while cancelling. Please try again.")
        except Exception:
            pass
        return ConversationHandler.END


# Superadmin callback handler
async def superadmin_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handle superadmin callback queries.

    Args:
        update: The update containing the callback query
        context: The context containing bot data
    """
    try:
        query = update.callback_query
        data = query.data
        
        if data == "superadmin:back":
            await superadmin_command(update, context)
        elif data == "superadmin:add_channel":
            await add_channel_command(update, context)
        elif data == "superadmin:broadcast":
            await start_broadcast_command(update, context)
        elif data == "superadmin:list_channels":
            await list_channels_command(update, context)
        elif data == "superadmin:system_settings":
            await system_settings_command(update, context)
        elif data == "superadmin:bot_config":
            await bot_config_command(update, context)
        elif data == "superadmin:users":
            await user_management_command(update, context)
        elif data == "superadmin:system_stats":
            await system_stats_command(update, context)
        elif data == "superadmin:back_to_admin":
            # Go back to admin panel
            try:
                from .admin.post_management import admin_command
            except ImportError:
                from admin.post_management import admin_command
            await admin_command(update, context)
        elif data.startswith("channel_manage:"):
            await manage_channel(update, context)
        elif any(data.startswith(prefix) for prefix in ["channel_toggle_status:", "channel_toggle_post:", "channel_toggle_sub:"]):
            await toggle_channel_setting(update, context)
        elif data.startswith("channel_delete:"):
            await delete_channel(update, context)
        elif data.startswith("users:"):
            await user_management_callback(update, context)
        elif data.startswith("system:"):
            await system_settings_callback(update, context)
        elif data.startswith("bot:"):
            await bot_config_callback(update, context)
        else:
            await query.answer("Unknown superadmin action")
        
    except Exception as e:
        logger.error(f"Error in superadmin callback handler: {e}")
        await update.callback_query.answer("An error occurred. Please try again later.")


async def user_management_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle user management callback queries."""
    try:
        query = update.callback_query
        await query.answer()
        data = query.data
        
        if data == "users:list_all":
            with get_db_session() as db:
                users = db.query(User).order_by(User.created_at.desc()).limit(20).all()
            
            if not users:
                await query.edit_message_text("No users found.")
                return
                
            user_list = "\n".join([
                f"• {user.telegram_id} - {user.username or 'No username'} "
                f"{'(Superadmin)' if user.role=='superadmin' else ('(Admin)' if user.role=='admin' else '')}"
                for user in users
            ])
            
            keyboard = [[InlineKeyboardButton("Back", callback_data="superadmin:users")]]
            await query.edit_message_text(
                f"<b>All Users (last 20):</b>\n\n{html.escape(user_list)}",
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            
        elif data == "users:list_admins":
            with get_db_session() as db:
                admins = db.query(User).filter(User.role.in_(["admin", "superadmin"]) ).all()
            
            if not admins:
                await query.edit_message_text("No admin users found.")
                return
                
            admin_list = "\n".join([
                f"• {admin.telegram_id} - {admin.username or 'No username'} {'(Superadmin)' if admin.role=='superadmin' else ''}"
                for admin in admins
            ])
            
            keyboard = [[InlineKeyboardButton("Back", callback_data="superadmin:users")]]
            await query.edit_message_text(
                f"<b>Admin Users:</b>\n\n{html.escape(admin_list)}",
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            
        elif data in ["users:promote", "users:demote"]:
            action = "promote" if data == "users:promote" else "demote"
            await query.edit_message_text(
                f"User {action} functionality coming soon!\n\n"
                "This will allow you to promote/demote users to/from admin status.",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("Back", callback_data="superadmin:users")
                ]])
            )
        else:
            await query.answer("Unknown user management action")
            
    except Exception as e:
        logger.error(f"Error in user management callback: {e}")
        await update.callback_query.answer("An error occurred.")


async def system_settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle system settings callback queries."""
    try:
        query = update.callback_query
        await query.answer()
        data = query.data
        
        setting_name = data.split(":")[1] if ":" in data else "unknown"
        
        await query.edit_message_text(
            f"<b>{html.escape(setting_name.title())} Settings</b>\n\n"
            "This functionality is coming soon!\n"
            f"You'll be able to configure {html.escape(setting_name)} settings here.",
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup([[ 
                InlineKeyboardButton("Back", callback_data="superadmin:system_settings")
            ]])
        )
        
    except Exception as e:
        logger.error(f"Error in system settings callback: {e}")
        await update.callback_query.answer("An error occurred.")


async def bot_config_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle bot config callback queries."""
    try:
        query = update.callback_query
        await query.answer()
        data = query.data
        
        if data == "superadmin:bot_config":
            # Show bot configuration menu
            keyboard = [
                [InlineKeyboardButton("🚀 Start/Restart Bot", callback_data="bot:start")],
                [InlineKeyboardButton("⏹️ Stop Bot", callback_data="bot:stop")],
                [InlineKeyboardButton("📊 Bot Status", callback_data="bot:status")],
                [InlineKeyboardButton("🔙 Back", callback_data="superadmin:main")]
            ]
            
            await query.edit_message_text(
                "<b>🤖 Bot Configuration</b>\n\n"
                "Manage your bot's operation:\n"
                "• Start/Restart the bot\n"
                "• Stop the bot\n"
                "• Check bot status",
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            
        elif data == "bot:start":
            try:
                # This would typically restart the bot
                # For now, we'll just show a success message
                await query.edit_message_text(
                    "<b>✅ Bot Started Successfully!</b>\n\n"
                    "The bot is now running and ready to handle requests.\n\n"
                    "<b>Note:</b> In a production environment, this command would restart the bot service.",
                    parse_mode='HTML',
                    reply_markup=InlineKeyboardMarkup([[ 
                        InlineKeyboardButton("🔙 Back to Bot Config", callback_data="superadmin:bot_config")
                    ]])
                )
                logger.info(f"Superadmin {update.effective_user.id} attempted to start the bot")
            except Exception as e:
                logger.error(f"Error starting bot: {e}")
                await query.edit_message_text(
                    "<b>❌ Error Starting Bot</b>\n\n"
                    f"Error: {html.escape(str(e))}\n\n"
                    "Please check the logs for more details.",
                    parse_mode='HTML',
                    reply_markup=InlineKeyboardMarkup([[ 
                        InlineKeyboardButton("🔙 Back to Bot Config", callback_data="superadmin:bot_config")
                    ]])
                )
                
        elif data == "bot:stop":
            await query.edit_message_text(
                "<b>⏹️ Bot Stop</b>\n\n"
                "<b>⚠️ Warning:</b> Stopping the bot will prevent it from responding to users.\n\n"
                "This functionality is coming soon!\n"
                "You'll be able to safely stop the bot here.",
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup([[ 
                    InlineKeyboardButton("🔙 Back to Bot Config", callback_data="superadmin:bot_config")
                ]])
            )
            
        elif data == "bot:status":
            # Show bot status
            try:
                # Try to get bot info from context
                bot_info = await context.bot.get_me()
                
                await query.edit_message_text(
                    f"<b>📊 Bot Status</b>\n\n"
                    f"<b>Bot Name:</b> {html.escape(bot_info.first_name or '')}\n"
                    f"<b>Username:</b> @{html.escape(bot_info.username or '')}\n"
                    f"<b>Bot ID:</b> {bot_info.id}\n"
                    f"<b>Status:</b> 🟢 Running\n\n"
                    f"<b>Last Updated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                    parse_mode='HTML',
                    reply_markup=InlineKeyboardMarkup([[ 
                        InlineKeyboardButton("🔙 Back to Bot Config", callback_data="superadmin:bot_config")
                    ]])
                )
            except Exception as e:
                logger.error(f"Error getting bot status: {e}")
                await query.edit_message_text(
                    "<b>❌ Error Getting Bot Status</b>\n\n"
                    f"Error: {html.escape(str(e))}\n\n"
                    "Please check the logs for more details.",
                    parse_mode='HTML',
                    reply_markup=InlineKeyboardMarkup([[ 
                        InlineKeyboardButton("🔙 Back to Bot Config", callback_data="superadmin:bot_config")
                    ]])
                )
        else:
            config_name = data.split(":")[1] if ":" in data else "unknown"
            
            await query.edit_message_text(
                f"<b>{html.escape(config_name.title())} Configuration</b>\n\n"
                "This functionality is coming soon!\n"
                f"You'll be able to configure {html.escape(config_name)} settings here.",
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup([[ 
                    InlineKeyboardButton("Back", callback_data="superadmin:bot_config")
                ]])
            )
        
    except Exception as e:
        logger.error(f"Error in bot config callback: {e}")
        await update.callback_query.answer("An error occurred.")


@require_role("superadmin")
async def start_broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Start superadmin broadcast flow: ask for message content."""
    try:
        text = (
            "<b>📣 Broadcast Message</b>\n\n"
            "Send the message you want to broadcast to all users.\n\n"
            "You can send: text, photo, video, or document with a caption.\n\n"
            "Send /cancel to abort."
        )
        if update.callback_query:
            await update.callback_query.answer()
            await update.callback_query.edit_message_text(text, parse_mode='HTML')
        else:
            await update.message.reply_text(text, parse_mode='HTML')
        context.user_data.clear()
        # Defaults
        context.user_data['broadcast_target'] = 'all'  # all | admins | superadmins | users
        context.user_data['broadcast_buttons'] = []
        return BROADCAST_WAITING_MESSAGE
    except Exception as e:
        logger.error(f"Error starting broadcast: {e}")
        await _reply_text(update, context, "An error occurred. Please try again later.")
        return ConversationHandler.END


async def _extract_broadcast_payload(update: Update) -> Dict[str, Any]:
    message = update.message
    payload: Dict[str, Any] = {"type": "text", "text": message.text or message.caption or ""}
    if getattr(message, 'photo', None):
        # Largest photo size is last
        payload = {
            "type": "photo",
            "file_id": message.photo[-1].file_id,
            "caption": message.caption or "",
        }
    elif getattr(message, 'video', None):
        payload = {
            "type": "video",
            "file_id": message.video.file_id,
            "caption": message.caption or "",
        }
    elif getattr(message, 'document', None):
        payload = {
            "type": "document",
            "file_id": message.document.file_id,
            "caption": message.caption or "",
        }
    return payload


@require_role("superadmin")
async def receive_broadcast_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Receive the message/media to broadcast and ask for confirmation."""
    try:
        payload = await _extract_broadcast_payload(update)
        context.user_data['broadcast_payload'] = payload

        # Keep payload
        preview_text = "<b>Preview</b>\n\n" + html.escape(payload.get('text') or payload.get('caption') or "")
        target_label = context.user_data.get('broadcast_target', 'all').title()
        keyboard = [
            [InlineKeyboardButton("🎯 Target: " + target_label, callback_data="broadcast:target"),
             InlineKeyboardButton("🔗 Add Buttons", callback_data="broadcast:add_buttons")],
            [InlineKeyboardButton("✅ Send", callback_data="broadcast:confirm"),
             InlineKeyboardButton("❌ Cancel", callback_data="broadcast:cancel")]
        ]

        # Try to send a preview similar to original type
        if payload['type'] == 'text':
            await update.message.reply_text(
                "<b>📣 Broadcast Preview</b>\n\n" + _escape_html(payload['text']),
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        elif payload['type'] == 'photo':
            await update.message.reply_photo(
                photo=payload['file_id'],
                caption="📣 Broadcast Preview\n\n" + (payload['caption'] or ""),
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        elif payload['type'] == 'video':
            await update.message.reply_video(
                video=payload['file_id'],
                caption="📣 Broadcast Preview\n\n" + (payload['caption'] or ""),
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        elif payload['type'] == 'document':
            await update.message.reply_document(
                document=payload['file_id'],
                caption="📣 Broadcast Preview\n\n" + (payload['caption'] or ""),
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )

        return BROADCAST_CONFIRMING
    except Exception as e:
        logger.error(f"Error receiving broadcast message: {e}")
        await update.message.reply_text("Failed to process your message. Try again or /cancel.")
        return BROADCAST_WAITING_MESSAGE


@require_role("superadmin")
async def confirm_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Confirm and send the broadcast to all users."""
    try:
        query = update.callback_query
        await query.answer()
        data = query.data

        if data == "broadcast:cancel":
            context.user_data.clear()
            await query.edit_message_text("Broadcast cancelled.")
            return ConversationHandler.END

        if data != "broadcast:confirm":
            await query.answer("Unknown action")
            return BROADCAST_CONFIRMING

        payload = context.user_data.get('broadcast_payload')
        if not payload:
            await query.edit_message_text("No message to broadcast.")
            return ConversationHandler.END

        # Build reply markup from buttons
        reply_markup = None
        buttons = context.user_data.get('broadcast_buttons') or []
        if buttons:
            rows = []
            row: list = []
            for idx, btn in enumerate(buttons):
                row.append(InlineKeyboardButton(btn['text'], url=btn['url']))
                if len(row) == 2:
                    rows.append(row)
                    row = []
            if row:
                rows.append(row)
            reply_markup = InlineKeyboardMarkup(rows)

        # Select recipients by target
        target = context.user_data.get('broadcast_target', 'all')
        role_filter = None
        if target == 'admins':
            role_filter = ['admin']
        elif target == 'superadmins':
            role_filter = ['superadmin']
        elif target == 'users':
            role_filter = ['user']

        # Fetch users
        sent = 0
        failed = 0
        with get_db_session() as db:
            q = db.query(User.telegram_id)
            if role_filter:
                q = q.filter(User.role.in_(role_filter))
            users = q.all()

        # Send with basic rate control
        import asyncio
        for (telegram_id,) in users:
            try:
                if payload['type'] == 'text':
                    await context.bot.send_message(
                        chat_id=telegram_id,
                        text=payload['text'],
                        parse_mode='Markdown',
                        reply_markup=reply_markup
                    )
                elif payload['type'] == 'photo':
                    await context.bot.send_photo(
                        chat_id=telegram_id,
                        photo=payload['file_id'],
                        caption=payload.get('caption'),
                        parse_mode='Markdown',
                        reply_markup=reply_markup
                    )
                elif payload['type'] == 'video':
                    await context.bot.send_video(
                        chat_id=telegram_id,
                        video=payload['file_id'],
                        caption=payload.get('caption'),
                        parse_mode='Markdown',
                        reply_markup=reply_markup
                    )
                elif payload['type'] == 'document':
                    await context.bot.send_document(
                        chat_id=telegram_id,
                        document=payload['file_id'],
                        caption=payload.get('caption'),
                        parse_mode='Markdown',
                        reply_markup=reply_markup
                    )
                sent += 1
            except TelegramError as te:
                failed += 1
                logger.warning(f"Broadcast failed to {telegram_id}: {te}")
            except Exception as e:
                failed += 1
                logger.error(f"Broadcast error to {telegram_id}: {e}")
            # Simple throttle to avoid hitting flood limits
            await asyncio.sleep(0.03)

        await query.edit_message_text(
            f"<b>📣 Broadcast Finished</b>\n\nSent: {sent}\nFailed: {failed}",
            parse_mode='HTML'
        )
        context.user_data.clear()
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"Error confirming broadcast: {e}")
        await update.callback_query.answer("An error occurred. Please try again later.")
        return ConversationHandler.END


@require_role("superadmin")
async def broadcast_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle broadcast inline actions: target toggle, add buttons, cancel."""
    try:
        query = update.callback_query
        await query.answer()
        data = query.data

        if data == "broadcast:cancel":
            context.user_data.clear()
            await query.edit_message_text("Broadcast cancelled.")
            return ConversationHandler.END

        if data == "broadcast:target":
            current = context.user_data.get('broadcast_target', 'all')
            order = ['all', 'admins', 'superadmins', 'users']
            next_idx = (order.index(current) + 1) % len(order)
            context.user_data['broadcast_target'] = order[next_idx]
            # Re-render preview by triggering a no-op edit with updated keyboard
            payload = context.user_data.get('broadcast_payload')
            if not payload:
                await query.edit_message_text("No message to broadcast.")
                return ConversationHandler.END
            target_label = context.user_data['broadcast_target'].title()
            keyboard = [
                [InlineKeyboardButton("🎯 Target: " + target_label, callback_data="broadcast:target"),
                 InlineKeyboardButton("🔗 Add Buttons", callback_data="broadcast:add_buttons")],
                [InlineKeyboardButton("✅ Send", callback_data="broadcast:confirm"),
                 InlineKeyboardButton("❌ Cancel", callback_data="broadcast:cancel")]
            ]
            # Edit caption/text depending on type to just update keyboard
            try:
                await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(keyboard))
            except Exception:
                # Fallback: edit whole message text
                await query.edit_message_text("Target updated.", reply_markup=InlineKeyboardMarkup(keyboard))
            return BROADCAST_CONFIRMING

        if data == "broadcast:add_buttons":
            await query.edit_message_text(
                "Send buttons (one per line) in format: Label | https://example.com\n\nSend /cancel to abort.",
                parse_mode='HTML'
            )
            return BROADCAST_WAITING_BUTTONS

        if data in ("broadcast:confirm",):
            return await confirm_broadcast(update, context)

        # Unknown action
        await query.answer("Unknown action")
        return BROADCAST_CONFIRMING
    except Exception as e:
        logger.error(f"Error in broadcast callback: {e}")
        await update.callback_query.answer("An error occurred.")
        return ConversationHandler.END


@require_role("superadmin")
async def receive_broadcast_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Parse buttons input and return to confirmation with updated preview."""
    try:
        text = (update.message.text or "").strip()
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        buttons: list = []
        import re as _re
        url_re = _re.compile(r"^https?://")
        for line in lines:
            # split by '|' or '-' delimiter
            if '|' in line:
                parts = [p.strip() for p in line.split('|', 1)]
            elif '-' in line:
                parts = [p.strip() for p in line.split('-', 1)]
            else:
                continue
            if len(parts) != 2:
                continue
            label, url = parts
            if not label or not url_re.match(url):
                continue
            buttons.append({"text": label, "url": url})

        context.user_data['broadcast_buttons'] = buttons

        # Re-show preview prompt
        payload = context.user_data.get('broadcast_payload')
        target_label = context.user_data.get('broadcast_target', 'all').title()
        keyboard = [
            [InlineKeyboardButton("🎯 Target: " + target_label, callback_data="broadcast:target"),
             InlineKeyboardButton("🔗 Add Buttons", callback_data="broadcast:add_buttons")],
            [InlineKeyboardButton("✅ Send", callback_data="broadcast:confirm"),
             InlineKeyboardButton("❌ Cancel", callback_data="broadcast:cancel")]
        ]

        if payload['type'] == 'text':
            await update.message.reply_text(
                "<b>📣 Broadcast Preview</b>\n\n" + _escape_html(payload['text']),
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        elif payload['type'] == 'photo':
            await update.message.reply_photo(
                photo=payload['file_id'],
                caption="📣 Broadcast Preview\n\n" + (payload['caption'] or ""),
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        elif payload['type'] == 'video':
            await update.message.reply_video(
                video=payload['file_id'],
                caption="📣 Broadcast Preview\n\n" + (payload['caption'] or ""),
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        elif payload['type'] == 'document':
            await update.message.reply_document(
                document=payload['file_id'],
                caption="📣 Broadcast Preview\n\n" + (payload['caption'] or ""),
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )

        return BROADCAST_CONFIRMING
    except Exception as e:
        logger.error(f"Error receiving broadcast buttons: {e}")
        await update.message.reply_text("Failed to parse buttons. Please try again or /cancel.")
        return BROADCAST_WAITING_BUTTONS