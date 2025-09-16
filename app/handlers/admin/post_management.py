"""
Post management handlers for creating, editing, and managing posts.
"""

import logging
import re
from datetime import datetime
import html as _html
from typing import Optional, List
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler, CommandHandler, MessageHandler, filters
from telegram.error import TelegramError
from sqlalchemy.orm import joinedload

from .base import (
    _reply_text, SELECTING_CHANNEL, SENDING_CONTENT, ADDING_BUTTONS, 
    CONFIRMING, SCHEDULING, FORWARDING_POST, FORWARD_ADDING_BUTTONS, 
    FORWARD_CONFIRMING, BOT_USERNAME, User, Post, 
    VoteButton, Channel, VotingSet, require_role
)

# Import database session directly
try:
    from app.db import get_db_session
except ImportError:
    try:
        from ..db import get_db_session  # pyright: ignore[reportMissingImports]
    except ImportError:
        from db import get_db_session

# Import these from the main modules
try:
    from app.utils import is_admin
except ImportError:
    try:
        from ..utils import is_admin  # pyright: ignore[reportMissingImports]
    except ImportError:
        from utils import is_admin

logger = logging.getLogger(__name__)
class AddVotingStates:
    selecting_voting_set = 100
    waiting_forward = 101
    confirming = 102

def create_voting_set_selection_keyboard(voting_sets: List["VotingSet"]) -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = []
    for vs in voting_sets:
        rows.append([
            InlineKeyboardButton(
                f"🗳️ {vs.name}", callback_data=f"select_voting_set:{vs.id}"
            )
        ])
    rows.append([InlineKeyboardButton("❌ Cancel", callback_data="admin:cancel")])
    return InlineKeyboardMarkup(rows)

@require_role("admin")
async def cmd_add_voting(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        message = update.message
        if not message or not message.reply_to_message or not getattr(message.reply_to_message, 'forward_origin', None):
            await message.reply_text(
                "📌 Usage:\n\n1) Go to the channel\n2) Forward the target post here\n3) Reply to that forwarded message and send /add_voting",
                parse_mode='Markdown'
            )
            return

        fwd = message.reply_to_message.forward_origin
        fwd_chat = getattr(fwd, 'chat', None)
        if not fwd_chat or getattr(fwd_chat, 'type', None) != 'channel':
            await message.reply_text("❌ The replied message is not a forwarded channel post.")
            return

        channel_id = fwd_chat.id
        source_message_id = getattr(message.reply_to_message, 'forward_origin', None).message_id if getattr(message.reply_to_message, 'forward_origin', None) else None

        # Verify channel exists in DB and is managed
        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.telegram_chat_id == channel_id).first()
            if not channel:
                await message.reply_text("❌ This channel is not managed by the bot. Add it first in superadmin panel.")
                return

            voting_sets = db.query(VotingSet).all()

        if not voting_sets:
            await message.reply_text("❌ No voting sets available. Create one in admin panel.")
            return

        context.user_data['add_voting_ctx'] = {
            'channel_id': channel_id,
            'message_id': source_message_id
        }

        keyboard = create_voting_set_selection_keyboard(voting_sets)
        await message.reply_text("🗳️ Select a voting set:", reply_markup=keyboard, parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error in cmd_add_voting: {e}")
        await update.message.reply_text("❌ Error occurred.")

@require_role("admin")
async def start_add_voting(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Entry from admin button to start add-voting flow: ask user to reply to a forwarded channel post."""
    try:
        query = update.callback_query
        if query:
            await query.answer()
            # Build helper keyboard: channel links + back/cancel
            rows: List[List[InlineKeyboardButton]] = []
            try:
                with get_db_session() as db:
                    channels = db.query(Channel).filter(
                        Channel.is_active == True,
                        Channel.for_post_creation == True
                    ).all()
                for ch in channels[:6]:
                    if ch.username:
                        url = f"https://t.me/{ch.username}"
                    else:
                        internal_id = str(abs(ch.telegram_chat_id))
                        if internal_id.startswith("100"):
                            internal_id = internal_id[3:]
                        url = f"https://t.me/c/{internal_id}"
                    rows.append([InlineKeyboardButton(f"📢 {ch.title}", url=url)])
            except Exception:
                pass
            rows.append([InlineKeyboardButton("🔙 Back", callback_data="admin:back"), InlineKeyboardButton("❌ Cancel", callback_data="admin:cancel")])

            instructions = (
                "📤 <b>Add Voting Buttons to Existing Post</b>\n\n"
                "1️⃣ Open a channel (use buttons below) and forward the target post here.\n"
                "2️⃣ Then pick a voting set and confirm."
            )
            await query.edit_message_text(instructions, parse_mode='HTML', reply_markup=InlineKeyboardMarkup(rows))
            return AddVotingStates.waiting_forward
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"Error in start_add_voting: {e}")
        return ConversationHandler.END

@require_role("admin")
async def receive_forward_for_add_voting(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle admin reply to a forwarded channel message; then show voting set selection."""
    try:
        msg = update.message
        # Accept either a directly forwarded message, or a reply to a forwarded message
        fwd_origin = None
        fwd_chat = None
        source_message_id = None
        if getattr(msg, 'forward_origin', None):
            fwd_origin = msg.forward_origin
            fwd_chat = getattr(fwd_origin, 'chat', None)
            source_message_id = getattr(fwd_origin, 'message_id', None)
        elif getattr(msg, 'reply_to_message', None) and getattr(msg.reply_to_message, 'forward_origin', None):
            fwd_origin = msg.reply_to_message.forward_origin
            fwd_chat = getattr(fwd_origin, 'chat', None)
            source_message_id = getattr(fwd_origin, 'message_id', None)
        else:
            await msg.reply_text("❌ Please forward a channel post here.")
            return AddVotingStates.waiting_forward

        if not fwd_chat or getattr(fwd_chat, 'type', None) != 'channel':
            await msg.reply_text("❌ This is not a forwarded channel post.")
            return AddVotingStates.waiting_forward

        channel_id = fwd_chat.id
        if not source_message_id:
            await msg.reply_text("❌ Could not detect original message id. Make sure it is a forwarded post.")
            return AddVotingStates.waiting_forward

        with get_db_session() as db:
            # Attempt multiple identifiers to match the channel robustly
            ids_to_try = []
            try:
                ids_to_try.append(int(channel_id))
            except Exception:
                pass
            try:
                abs_id = abs(int(channel_id))
                ids_to_try.append(abs_id)
                # Reconstruct -100 prefix variant if needed
                if not str(abs_id).startswith("100"):
                    try:
                        ids_to_try.append(int("-100" + str(abs_id)))
                    except Exception:
                        pass
            except Exception:
                pass

            channel = None
            if ids_to_try:
                channel = db.query(Channel).filter(Channel.telegram_chat_id.in_(ids_to_try)).first()

            if not channel:
                ch_username = getattr(fwd_chat, 'username', None)
                if ch_username:
                    channel = db.query(Channel).filter(Channel.username == ch_username).first()

            if not channel:
                # As a last resort, try by title (can be non-unique, so pick first)
                ch_title = getattr(fwd_chat, 'title', None)
                if ch_title:
                    channel = db.query(Channel).filter(Channel.title == ch_title).first()

            if not channel:
                await msg.reply_text("❌ This channel is not managed by the bot. Add it first in superadmin panel.")
                return ConversationHandler.END
            voting_sets = db.query(VotingSet).all()

        if not voting_sets:
            await msg.reply_text("❌ No voting sets available. Create one in admin panel.")
            return ConversationHandler.END

        context.user_data['add_voting_ctx'] = {
            'channel_id': channel_id,
            'message_id': source_message_id
        }

        keyboard = create_voting_set_selection_keyboard(voting_sets)
        await msg.reply_text("🗳️ Select a voting set:", reply_markup=keyboard, parse_mode='Markdown')
        return AddVotingStates.selecting_voting_set
    except Exception as e:
        logger.error(f"Error in receive_forward_for_add_voting: {e}")
        await update.message.reply_text("❌ Error occurred.")
        return ConversationHandler.END
@require_role("admin")
async def select_voting_set_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        if not query.data.startswith("select_voting_set:"):
            await query.answer("❌ Invalid data")
            return

        voting_set_id = int(query.data.split(":", 1)[1])
        data = context.user_data.get('add_voting_ctx') or {}
        channel_id = data.get('channel_id')
        message_id = data.get('message_id')
        if not channel_id or not message_id:
            await query.edit_message_text("❌ Context missing. Start again with /add_voting")
            return

        # Build keyboard from voting set and show confirmation
        with get_db_session() as db:
            voting_set = db.query(VotingSet).filter(VotingSet.id == voting_set_id).first()
            if not voting_set:
                await query.edit_message_text("❌ Voting set not found")
                return
            buttons = voting_set.get_buttons()[:20]

        # Store choice
        context.user_data['add_voting_ctx']['voting_set_id'] = voting_set_id

        summary = (
            "✅ <b>Confirm Adding Buttons</b>\n\n"
            f"📢 Channel ID: <code>{channel_id}</code>\n"
            f"📝 Message ID: <code>{message_id}</code>\n"
            f"🗳️ Voting Set: <b>{voting_set.name}</b>\n\n"
            "Proceed to attach buttons to the channel post?"
        )
        confirm_kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Confirm", callback_data=f"confirm_add_voting:{voting_set_id}")],
            [InlineKeyboardButton("❌ Cancel", callback_data="admin:cancel")]
        ])
        await query.edit_message_text(summary, parse_mode='HTML', reply_markup=confirm_kb)
        return AddVotingStates.confirming
    except Exception as e:
        logger.error(f"Error in select_voting_set_callback: {e}")
        try:
            await update.callback_query.answer("❌ Error", show_alert=True)
        except Exception:
            pass
        return ConversationHandler.END
@require_role("admin")
async def confirm_add_voting_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        query = update.callback_query
        await query.answer()
        data = context.user_data.get('add_voting_ctx') or {}
        channel_id = data.get('channel_id')
        message_id = data.get('message_id')
        voting_set_id = data.get('voting_set_id')
        if not channel_id or not message_id or not voting_set_id:
            await query.edit_message_text("❌ Missing context. Start again.")
            return ConversationHandler.END

        with get_db_session() as db:
            voting_set = db.query(VotingSet).filter(VotingSet.id == voting_set_id).first()
            if not voting_set:
                await query.edit_message_text("❌ Voting set not found")
                return ConversationHandler.END
            buttons = voting_set.get_buttons()[:20]

        from telegram import InlineKeyboardMarkup, InlineKeyboardButton
        try:
            from settings import BOT_USERNAME
        except ImportError:
            BOT_USERNAME = None

        # Ensure a Post exists for this channel message and create VoteButtons for it
        with get_db_session() as db:
            # Resolve Channel by Telegram chat id
            channel_row = db.query(Channel).filter(Channel.telegram_chat_id == channel_id).first()
            if not channel_row:
                await query.edit_message_text("❌ Channel not registered in the bot. Add it first in superadmin panel.")
                return ConversationHandler.END

            # Get or create a Post record for this existing channel message
            post_row = db.query(Post).options(joinedload(Post.vote_buttons)).filter(
                Post.channel_id == channel_row.id,
                Post.chat_message_id == message_id
            ).first()

            if not post_row:
                # Determine creator
                db_user = db.query(User).filter(User.telegram_id == update.effective_user.id).first()
                post_row = Post(
                    channel_id=channel_row.id,
                    chat_message_id=message_id,  # Set the chat_message_id from the existing message
                    title=f"Forwarded post #{message_id}",
                    content="",
                    parse_mode='HTML',
                    disable_web_preview=False,
                    disable_notification=False,
                    is_sent=True,
                    sent_at=datetime.now(),
                    voting_allowed=True,
                    allow_vote_changes=False,
                    voting_set_id=voting_set_id,
                    created_by=(db_user.id if db_user else 0),
                    created_at=datetime.now()
                )
                db.add(post_row)
                db.flush()
                logger.info(f"Created new Post record {post_row.id} for existing channel message {message_id}")
            else:
                # Ensure existing post has the correct chat_message_id
                if post_row.chat_message_id != message_id:
                    post_row.chat_message_id = message_id
                    db.commit()
                    logger.info(f"Updated existing Post record {post_row.id} with chat_message_id {message_id}")

            # If no buttons exist for this post, create them
            if not post_row.vote_buttons:
                for idx, name in enumerate(buttons, start=1):
                    db.add(VoteButton(
                        post_id=post_row.id,
                        label=name,
                        callback_key=make_callback_key(post_row.id, idx),
                        total_votes=0
                    ))
                db.commit()  # Commit the VoteButton creation

            # Always re-query buttons to ensure we have fresh instances
            fresh_buttons: List[VoteButton] = db.query(VoteButton).filter(VoteButton.post_id == post_row.id).order_by(VoteButton.id.asc()).all()
            
            # Debug logging for button creation
            logger.info(f"Created/found {len(fresh_buttons)} buttons for post {post_row.id}: {[(b.id, b.label) for b in fresh_buttons]}")

            # Build 2-column keyboard with deep links using real button IDs
            rows: List[List[InlineKeyboardButton]] = []
            current_row: List[InlineKeyboardButton] = []
            for vb in fresh_buttons:
                label = f"{vb.label} ({vb.total_votes})"
                if BOT_USERNAME and message_id:
                    url = f"https://t.me/{BOT_USERNAME}?start=vote_{vb.id}_p_{message_id}"
                    btn = InlineKeyboardButton(label, url=url)
                else:
                    btn = InlineKeyboardButton(label, callback_data=vb.callback_key)
                current_row.append(btn)
                if len(current_row) == 2:
                    rows.append(current_row)
                    current_row = []
            if current_row:
                rows.append(current_row)
            markup = InlineKeyboardMarkup(rows)

            try:
                await context.bot.edit_message_reply_markup(chat_id=channel_id, message_id=message_id, reply_markup=markup)
            except Exception as e:
                # Ignore 'message is not modified' errors when markup is identical
                err_text = str(e).lower()
                if "message is not modified" in err_text or "not modified" in err_text:
                    logger.info(f"No changes in reply markup for channel {channel_id} message {message_id}; skipping update")
                else:
                    raise
        await query.edit_message_text("✅ Voting buttons added to the post.", parse_mode='Markdown', reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data="admin:back")]]))
        context.user_data.pop('add_voting_ctx', None)
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"Error in confirm_add_voting_callback: {e}")
        await update.callback_query.answer("❌ Error", show_alert=True)
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"Error in select_voting_set_callback: {e}")
        await update.callback_query.answer("❌ Error", show_alert=True)


def create_voting_post_keyboard(post: Post, buttons: List[VoteButton], message_id: int) -> InlineKeyboardMarkup:
    """Create a voting keyboard using post-attributed deeplinks.

    Deeplink format: https://t.me/{BOT_USERNAME}?start=vote_{button.id}_p_{message_id}
    """
    keyboard_rows: List[List[InlineKeyboardButton]] = []

    current_row: List[InlineKeyboardButton] = []
    for button in buttons:
        if BOT_USERNAME:
            url = f"https://t.me/{BOT_USERNAME}?start=vote_{button.id}_p_{message_id}"
            btn = InlineKeyboardButton(f"{button.label} ({button.total_votes})", url=url)
        else:
            btn = InlineKeyboardButton(f"{button.label} ({button.total_votes})", callback_data=button.callback_key)

        current_row.append(btn)
        if len(current_row) == 2:
            keyboard_rows.append(current_row)
            current_row = []

    if current_row:
        keyboard_rows.append(current_row)

    return InlineKeyboardMarkup(keyboard_rows) if keyboard_rows else None

@require_role("admin")
async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the /admin command."""
    try:
        user = update.effective_user
        logger.info(f"Admin command called by user {user.id} ({user.username})")
        
        if not is_admin(user.id):
            logger.warning(f"User {user.id} attempted to access admin panel without permissions")
            await _reply_text(update, context, "❌ You don't have admin permissions.")
            return

        logger.info(f"User {user.id} has admin permissions, showing admin panel")

        # Use professional keyboard factory for consistent layout
        from services.keyboards_factory import get_keyboard_factory
        keyboard = get_keyboard_factory().create_admin_menu_keyboard()
        logger.info("Admin menu keyboard created successfully")

        text = (
            "🔧 **Admin Panel**\n\n"
            "Welcome to the admin panel. Select an option:"
        )

        logger.info("Sending admin panel message")
        await _reply_text(
            update, context, text,
            parse_mode='Markdown',
            reply_markup=keyboard
        )
        logger.info("Admin panel message sent successfully")

    except Exception as e:
        logger.error(f"Error in admin command: {e}", exc_info=True)
        await _reply_text(update, context, "❌ An error occurred. Please try again.")


@require_role("admin")
async def create_post_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Start post creation process."""
    try:
        logger.info(f"Create post command called by user {update.effective_user.id}")
        
        # Check if user is admin
        user_id = update.effective_user.id
        logger.info(f"Checking admin status for user {user_id}")
        
        try:
            admin_status = is_admin(user_id)
            logger.info(f"Admin check result for user {user_id}: {admin_status}")
        except Exception as e:
            logger.error(f"Error checking admin status for user {user_id}: {e}", exc_info=True)
            admin_status = False
        
        if not admin_status:
            logger.warning(f"User {user_id} attempted to use create_post without admin permissions")
            await _reply_text(update, context, "❌ You don't have admin permissions.")
            return ConversationHandler.END
        
        logger.info(f"User {user_id} has admin permissions, proceeding with post creation")
        # Get available channels (only those enabled for post creation)
        logger.info("Attempting to get database session")
        try:
            logger.info("About to call get_db_session()")
            db_session = get_db_session()
            logger.info(f"get_db_session() returned: {type(db_session)}")
            
            with db_session as db:
                logger.info("Database session obtained successfully")
                logger.info(f"Database session type: {type(db)}")
                
                try:
                    # Try to filter by the new purpose field
                    logger.info("Attempting to query channels with for_post_creation=True")
                    channels = db.query(Channel).filter(
                        Channel.is_active == True,
                        Channel.for_post_creation == True
                    ).all()
                    logger.info(f"Found {len(channels)} channels with for_post_creation=True")
                except Exception as e:
                    logger.warning(f"Error filtering by for_post_creation, falling back to all active channels: {e}")
                    # Fallback: get all active channels if the new field doesn't exist yet
                    logger.info("Using fallback query for all active channels")
                    channels = db.query(Channel).filter(Channel.is_active == True).all()
                    logger.info(f"Fallback: Found {len(channels)} active channels")
                
                if not channels:
                    logger.warning("No channels found in database")
                    await _reply_text(
                        update, context,
                        "❌ No active channels found. Please add channels first using /add_channel"
                    )
                    return ConversationHandler.END
                    
                logger.info(f"Successfully retrieved {len(channels)} channels for post creation")
                
        except Exception as e:
            logger.error(f"Error getting database session: {e}", exc_info=True)
            logger.error(f"Exception type: {type(e)}")
            logger.error(f"Exception args: {e.args}")
            await _reply_text(update, context, f"❌ Database connection error: {str(e)}")
            return ConversationHandler.END

        # Create channel selection keyboard using factory
        logger.info("Creating channel selection keyboard")
        try:
            from services.keyboards_factory import get_keyboard_factory
            logger.info("Keyboard factory imported successfully")
            
            channel_data = [{'id': channel.id, 'title': channel.title} for channel in channels]
            logger.info(f"Channel data prepared: {channel_data}")
            
            keyboard = get_keyboard_factory().create_channel_selection_keyboard(channel_data)
            logger.info("Channel selection keyboard created successfully")
            
        except Exception as e:
            logger.error(f"Error creating keyboard: {e}", exc_info=True)
            await _reply_text(update, context, "❌ Error creating channel selection. Please try again.")
            return ConversationHandler.END

        text = (
            "📝 **Create New Post**\n\n"
            "Select a channel to post to:"
        )

        logger.info("Sending post creation message")
        try:
            await _reply_text(
                update, context, text,
                parse_mode='Markdown',
                reply_markup=keyboard
            )
            logger.info("Post creation message sent successfully")
        except Exception as e:
            logger.error(f"Error sending post creation message: {e}", exc_info=True)
            await _reply_text(update, context, "❌ Error sending message. Please try again.")
            return ConversationHandler.END

        return SELECTING_CHANNEL

    except Exception as e:
        logger.error(f"Error in create post command: {e}")
        await _reply_text(update, context, "❌ An error occurred. Please try again.")
        return ConversationHandler.END


async def channel_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle channel selection for post creation."""
    try:
        query = update.callback_query
        await query.answer()
        
        # Parse channel ID
        channel_id = int(query.data.split(":")[1])
        
        # Store channel ID in context
        context.user_data['post_data'] = {'channel_id': channel_id}
        
        # Get channel info
        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.id == channel_id).first()
            if not channel:
                await query.edit_message_text("❌ Channel not found.")
                return ConversationHandler.END

        text = (
            f"📝 **Create Post for {channel.title}**\n\n"
            "Send the post content (text, photo, video, or document).\n\n"
            "**Supported formats:**\n"
            "• Plain text\n"
            "• HTML formatting\n"
            "• Markdown formatting\n\n"
            "Use /cancel to cancel creation."
        )

        await query.edit_message_text(
            text,
            parse_mode='Markdown'
        )

        return SENDING_CONTENT

    except Exception as e:
        logger.error(f"Error in channel selected: {e}")
        await query.edit_message_text("❌ An error occurred. Please try again.")
        return ConversationHandler.END


async def content_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle post content reception."""
    try:
        message = update.message
        post_data = context.user_data.get('post_data', {})
        
        # Store content based on message type
        if message.text:
            post_data['content'] = message.text
            post_data['parse_mode'] = 'HTML'
        elif message.photo:
            post_data['content'] = f"[[MEDIA:photo:{message.photo[-1].file_id}]]\n{message.caption or ''}"
            post_data['parse_mode'] = 'HTML'
        elif message.video:
            post_data['content'] = f"[[MEDIA:video:{message.video.file_id}]]\n{message.caption or ''}"
            post_data['parse_mode'] = 'HTML'
        elif message.document:
            post_data['content'] = f"[[MEDIA:document:{message.document.file_id}]]\n{message.caption or ''}"
            post_data['parse_mode'] = 'HTML'
        else:
            await message.reply_text("❌ Unsupported message type. Please send text, photo, video, or document.")
            return SENDING_CONTENT

        # Preserve original message reference to keep formatting/entities via copy_message later
        try:
            post_data['source_chat_id'] = update.effective_chat.id
            post_data['source_message_id'] = message.message_id
        except Exception:
            # Fallbacks are not critical; if missing we will send using composed content
            pass

        context.user_data['post_data'] = post_data

        # Get voting sets for button selection
        with get_db_session() as db:
            voting_sets = db.query(VotingSet).all()

        # Create voting set selection keyboard
        keyboard = []
        
        # Add voting sets
        for voting_set in voting_sets:
            button_count = len(voting_set.get_buttons())
            keyboard.append([
                InlineKeyboardButton(
                    f"🗳️ {voting_set.name} ({button_count} buttons)",
                    callback_data=f"voting_set:{voting_set.id}"
                )
            ])
        
        # Add custom button option
        keyboard.append([InlineKeyboardButton("✏️ Custom Buttons", callback_data="voting_set:custom")])
        keyboard.append([InlineKeyboardButton("❌ No Buttons", callback_data="voting_set:none")])
        keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="admin:cancel")])

        # Safely render content preview using HTML with escaping
        preview_raw = post_data['content'][:200]
        preview_safe = _html.escape(preview_raw)
        text = (
            "🗳️ <b>Add Voting Buttons</b>\n\n"
            "Select a voting set for this post, create custom buttons, or choose 'No Buttons' to skip:\n\n"
            "<b>Content Preview:</b>\n"
            f"{preview_safe}{'...' if len(post_data['content']) > 200 else ''}"
        )

        await message.reply_text(
            text,
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

        return ADDING_BUTTONS

    except Exception as e:
        logger.error(f"Error in content received: {e}")
        await update.message.reply_text("❌ An error occurred. Please try again.")
        return ConversationHandler.END


async def voting_set_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle voting set selection."""
    try:
        query = update.callback_query
        await query.answer()
        
        post_data = context.user_data.get('post_data', {})
        
        if query.data == "voting_set:none":
            post_data['voting_set_id'] = None
            post_data['buttons'] = []
            post_data['use_voting_set'] = False
        elif query.data == "voting_set:custom":
            post_data['voting_set_id'] = None
            post_data['buttons'] = []
            post_data['use_voting_set'] = False
            
            # Show custom button input
            text = (
                "✏️ **Custom Voting Buttons**\n\n"
                "Send the button labels separated by commas.\n\n"
                "**Examples:**\n"
                "• Yes, No\n"
                "• Agree, Disagree, Neutral\n"
                "• Option A, Option B, Option C\n\n"
                "**Current content:**\n"
                f"{post_data['content'][:100]}{'...' if len(post_data['content']) > 100 else ''}"
            )
            
            await query.edit_message_text(text, parse_mode='Markdown')
            return ADDING_BUTTONS
        else:
            voting_set_id = int(query.data.split(":")[1])
            
            # Get voting set details
            with get_db_session() as db:
                voting_set = db.query(VotingSet).filter(VotingSet.id == voting_set_id).first()
                if not voting_set:
                    await query.edit_message_text("❌ Voting set not found.")
                    return ConversationHandler.END
                
                post_data['voting_set_id'] = voting_set_id
                post_data['buttons'] = voting_set.get_buttons()
                post_data['use_voting_set'] = True

        context.user_data['post_data'] = post_data

        # Show confirmation
        await show_post_confirmation(update, context, post_data)
        return CONFIRMING

    except Exception as e:
        logger.error(f"Error in voting set selected: {e}")
        await query.edit_message_text("❌ An error occurred. Please try again.")
        return ConversationHandler.END


async def custom_buttons_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle custom button input."""
    try:
        message = update.message
        post_data = context.user_data.get('post_data', {})
        
        # Parse button labels
        button_text = message.text.strip()
        if not button_text:
            await message.reply_text("❌ Please provide button labels separated by commas.")
            return ADDING_BUTTONS
        
        # Split by comma and clean up
        buttons = [btn.strip() for btn in button_text.split(',') if btn.strip()]
        
        if not buttons:
            await message.reply_text("❌ No valid button labels found. Please try again.")
            return ADDING_BUTTONS
        
        if len(buttons) > 10:
            await message.reply_text("❌ Too many buttons. Maximum 10 buttons allowed.")
            return ADDING_BUTTONS
        
        # Store buttons
        post_data['buttons'] = buttons
        post_data['use_voting_set'] = False
        context.user_data['post_data'] = post_data
        
        # Show confirmation
        await show_post_confirmation(update, context, post_data)
        return CONFIRMING
        
    except Exception as e:
        logger.error(f"Error in custom buttons received: {e}")
        await message.reply_text("❌ An error occurred. Please try again.")
        return ConversationHandler.END


async def show_post_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE, post_data: dict) -> None:
    """Show post confirmation with preview."""
    try:
        query = update.callback_query
        
        # Get channel info
        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.id == post_data['channel_id']).first()
            if not channel:
                await query.edit_message_text("❌ Channel not found.")
                return

        # Create confirmation text with escaped content preview
        preview_raw = post_data['content'][:300]
        preview_safe = _html.escape(preview_raw)
        text = (
            "📝 <b>Post Confirmation</b>\n\n"
            f"<b>Channel:</b> {_html.escape(channel.title)}\n"
            f"<b>Content:</b>\n{preview_safe}{'...' if len(post_data['content']) > 300 else ''}\n\n"
        )

        if post_data.get('buttons'):
            if post_data.get('use_voting_set'):
                text += f"**Voting Set:** {post_data.get('voting_set_name', 'Unknown')}\n"
            text += f"**Voting Buttons:** {', '.join(post_data['buttons'])}\n\n"
        else:
            text += "**Voting Buttons:** None\n\n"

        text += "**Actions:**"

        # Create confirmation keyboard
        keyboard = [
            [InlineKeyboardButton("✅ Confirm & Send", callback_data="confirm:send")],
            [InlineKeyboardButton("📝 Edit Content", callback_data="edit_content")],
            [InlineKeyboardButton("🗳️ Change Buttons", callback_data="change_buttons")],
            [InlineKeyboardButton("❌ Cancel", callback_data="admin:cancel")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show post confirmation: {e}")
        await query.edit_message_text("❌ An error occurred. Please try again.")


async def confirm_post(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle post confirmation."""
    try:
        query = update.callback_query
        await query.answer()
        
        if query.data == "edit_content":
            # Go back to content editing
            text = (
                "📝 **Edit Post Content**\n\n"
                "Send the new post content (text, photo, video, or document).\n\n"
                "Use /cancel to cancel creation."
            )
            await query.edit_message_text(text, parse_mode='Markdown')
            return SENDING_CONTENT
        
        elif query.data == "change_buttons":
            # Go back to button selection
            return await content_received(update, context)
        
        elif query.data == "confirm:send":
            # Create and send the post
            post_data = context.user_data.get('post_data', {})
            
            success = await create_and_send_post(update, context, post_data)
            
            if success:
                # Clear post data
                if 'post_data' in context.user_data:
                    del context.user_data['post_data']
                
                await query.edit_message_text(
                    "✅ **Post Created Successfully!**\n\n"
                    "The post has been sent to the channel with voting buttons.",
                    parse_mode='Markdown'
                )
            else:
                await query.edit_message_text(
                    "❌ **Failed to Create Post**\n\n"
                    "Please check bot permissions in the channel and try again.",
                    parse_mode='Markdown'
                )
            
            return ConversationHandler.END

    except Exception as e:
        logger.error(f"Error in confirm post: {e}")
        await query.edit_message_text("❌ An error occurred. Please try again.")
        return ConversationHandler.END


async def create_and_send_post(update: Update, context: ContextTypes.DEFAULT_TYPE, post_data: dict) -> bool:
    """Create and send the post to the channel."""
    try:
        with get_db_session() as db:
            # Get user ID
            user = update.effective_user
            db_user = db.query(User).filter(User.telegram_id == user.id).first()
            if not db_user:
                logger.error(f"User {user.id} not found in database")
                return False
            
            # Create post record
            post = Post(
                channel_id=post_data['channel_id'],
                title=post_data['content'][:100] + "..." if len(post_data['content']) > 100 else post_data['content'],
                content=post_data['content'],
                parse_mode=post_data.get('parse_mode', 'HTML'),
                disable_web_preview=False,
                disable_notification=False,
                voting_allowed=True,
                allow_vote_changes=False,
                voting_set_id=post_data.get('voting_set_id'),
                created_by=db_user.id,
                created_at=datetime.now()
            )
            
            db.add(post)
            db.flush()  # Get the post ID
            
            # Create vote buttons if specified
            if post_data.get('buttons'):
                for idx, button_label in enumerate(post_data['buttons'], start=1):
                    button = VoteButton(
                        post_id=post.id,
                        label=button_label,
                        callback_key=make_callback_key(post.id, idx),
                        total_votes=0
                    )
                    db.add(button)
            
            db.commit()
            
            # Send post to channel (pass source message identifiers to preserve formatting via copy_message)
            return await send_post_to_channel(
                context.application,
                post.id,
                source_chat_id=post_data.get('source_chat_id'),
                source_message_id=post_data.get('source_message_id')
            )
            
    except Exception as e:
        logger.error(f"Error creating and sending post: {e}")
        return False


async def send_post_to_channel(application, post_id: int, source_chat_id: Optional[int] = None, source_message_id: Optional[int] = None) -> bool:
    """Send a post to its designated channel."""
    try:
        with get_db_session() as db:
            post = db.query(Post).filter(Post.id == post_id).first()
            if not post:
                return False

            channel = db.query(Channel).filter(Channel.id == post.channel_id).first()
            if not channel:
                return False

            # Get vote buttons
            buttons = db.query(VoteButton).filter(VoteButton.post_id == post_id).all()

            # Phase 1: send message WITHOUT keyboard to obtain message_id for deeplinks
            if post.content:
                sent_message_id: Optional[int] = None

                # Prefer copying the original message to preserve all entities/formatting as-is
                if source_chat_id is not None and source_message_id is not None:
                    try:
                        copied = await application.bot.copy_message(
                            chat_id=channel.telegram_chat_id,
                            from_chat_id=source_chat_id,
                            message_id=source_message_id
                        )
                        # copy_message returns MessageId
                        sent_message_id = getattr(copied, 'message_id', None)
                        logger.info(f"Successfully copied message for post {post_id}, message_id: {sent_message_id}")
                    except Exception as e:
                        logger.warning(f"Failed to copy message for post {post_id}: {e}")
                        sent_message_id = None

                if sent_message_id is None:
                    # Fallback to composing the message based on stored content
                    try:
                        media_match = re.match(r"^\[\[MEDIA:(photo|video|document):([\w-]+)\]\]\n(.*)$", post.content, re.DOTALL)
                        if media_match:
                            media_type, file_id, caption = media_match.groups()
                            logger.info(f"Sending {media_type} for post {post_id}")
                            if media_type == 'photo':
                                sent_message = await application.bot.send_photo(
                                    chat_id=channel.telegram_chat_id,
                                    photo=file_id,
                                    caption=caption,
                                    parse_mode=post.parse_mode,
                                    disable_notification=post.disable_notification,
                                    reply_markup=None
                                )
                            elif media_type == 'video':
                                sent_message = await application.bot.send_video(
                                    chat_id=channel.telegram_chat_id,
                                    video=file_id,
                                    caption=caption,
                                    parse_mode=post.parse_mode,
                                    disable_notification=post.disable_notification,
                                    reply_markup=None
                                )
                            else:
                                sent_message = await application.bot.send_document(
                                    chat_id=channel.telegram_chat_id,
                                    document=file_id,
                                    caption=caption,
                                    parse_mode=post.parse_mode,
                                    disable_notification=post.disable_notification,
                                    reply_markup=None
                                )
                            sent_message_id = sent_message.message_id
                            logger.info(f"Successfully sent {media_type} for post {post_id}, message_id: {sent_message_id}")
                        else:
                            logger.info(f"Sending text message for post {post_id}")
                            sent_message = await application.bot.send_message(
                                chat_id=channel.telegram_chat_id,
                                text=post.content,
                                parse_mode=post.parse_mode,
                                disable_web_page_preview=post.disable_web_preview,
                                disable_notification=post.disable_notification,
                                reply_markup=None
                            )
                            sent_message_id = sent_message.message_id
                            logger.info(f"Successfully sent text message for post {post_id}, message_id: {sent_message_id}")
                    except Exception as e:
                        logger.error(f"Failed to send message for post {post_id}: {e}")
                        sent_message_id = None

                # Update post with message ID
                if sent_message_id is None:
                    logger.error(f"Failed to get message_id for post {post_id}. Cannot save post.")
                    return False
                    
                post.chat_message_id = sent_message_id
                post.is_sent = True
                post.sent_at = datetime.now()
                db.commit()
                logger.info(f"Successfully saved post {post_id} with chat_message_id: {sent_message_id}")

                # Phase 2: build keyboard using message_id-aware deeplinks and edit message
                keyboard = create_voting_post_keyboard(post, buttons, sent_message_id)
                if keyboard:
                    try:
                        await application.bot.edit_message_reply_markup(
                            chat_id=channel.telegram_chat_id,
                            message_id=sent_message_id,
                            reply_markup=keyboard
                        )
                    except Exception as e:
                        logger.error(f"Failed to edit message with keyboard for post {post.id}: {e}")

                logger.info(f"Post {post_id} sent to channel {channel.title} with voting keyboard")
                return True

        return False

    except Exception as e:
        logger.error(f"Error sending post {post_id} to channel: {e}")
        return False


async def cancel_creation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancel post creation."""
    try:
        logger.info(f"Cancel creation triggered by user {update.effective_user.id}")
        
        # Clear stored data
        if 'post_data' in context.user_data:
            del context.user_data['post_data']
        
        await _reply_text(
            update, context,
            "❌ **Post Creation Cancelled**\n\nUse /admin to access the admin panel.",
            parse_mode='Markdown'
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Error in cancel creation: {e}")
        return ConversationHandler.END


# Post management functions
async def post_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle post selection for editing."""
    try:
        query = update.callback_query
        data = query.data
        
        # Parse post ID from callback data
        if data.startswith("edit:post:"):
            post_id = int(data.split(":")[2])
        else:
            await query.answer("❌ Invalid callback data")
            return
        
        with get_db_session() as db:
            post = db.query(Post).filter(Post.id == post_id).first()
            if not post:
                await query.answer("❌ Post not found")
                return
            
            # Get vote button count for this post
            vote_buttons = db.query(VoteButton).filter(VoteButton.post_id == post_id).all()
            button_count = len(vote_buttons)
            
            # Show post details and editing options
            voting_status = "✅ **ACTIVE**" if post.voting_allowed else "❌ **STOPPED**"
            text = (
                f"📝 **Post Details**\n\n"
                f"**Title:** {post.title}\n"
                f"**Channel:** {post.channel.title if post.channel else 'Unknown'}\n"
                f"**Status:** {'✅ Sent' if post.is_sent else '⏳ Draft'}\n"
                f"**Voting Status:** {voting_status}\n"
                f"**Vote Buttons:** {button_count} buttons\n"
                f"**Vote Changes:** {'✅ Allowed' if post.allow_vote_changes else '❌ Not Allowed'}\n"
                f"**Created:** {post.created_at.strftime('%Y-%m-%d %H:%M') if post.created_at else 'Unknown'}\n\n"
                f"**Content Preview:**\n{post.content[:200]}{'...' if len(post.content) > 200 else ''}"
            )
            
            # Create conditional keyboard based on voting status
            keyboard = [
                [InlineKeyboardButton("📊 View Stats", callback_data=f"stats:post:{post_id}")],
                [InlineKeyboardButton("🔄 Update Vote Counts", callback_data=f"update_counts:post:{post_id}")]
            ]
            
            # Add voting control buttons based on current status
            if post.voting_allowed:
                keyboard.append([InlineKeyboardButton("⏹️ Stop Voting", callback_data=f"stop_vote:post:{post_id}")])
            else:
                keyboard.append([InlineKeyboardButton("▶️ Restart Voting", callback_data=f"restart_vote:post:{post_id}")])
            
            # Add send button if not sent
            if not post.is_sent:
                keyboard.append([InlineKeyboardButton("📤 Send Now", callback_data=f"send_now:post:{post_id}")])
            
            keyboard.append([InlineKeyboardButton("🔙 Back to Posts", callback_data="admin:posts")])
            
            await query.edit_message_text(
                text,
                parse_mode='Markdown',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            
    except Exception as e:
        logger.error(f"Error in post_selected: {e}")
        await query.answer("❌ An error occurred")


async def manage_posts_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle post management callbacks."""
    try:
        query = update.callback_query
        data = query.data
        
        if data.startswith("posts:"):
            # Handle posts list navigation
            await manage_posts_command(update, context)
        elif data.startswith("post:"):
            # Handle individual post actions
            await post_selected(update, context)
        else:
            await query.answer("❌ Invalid callback data")
            
    except Exception as e:
        logger.error(f"Error in manage_posts_callback_handler: {e}")
        await query.answer("❌ An error occurred")


async def manage_posts_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show list of posts for management."""
    try:
        query = update.callback_query
        
        with get_db_session() as db:
            # Get all posts with pagination
            posts = db.query(Post).order_by(Post.created_at.desc()).limit(10).all()
            
            if not posts:
                text = "📝 **No posts found**\n\nCreate your first post using /create_post"
                keyboard = [[InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]]
            else:
                text = "📝 **Manage Posts**\n\nSelect a post to manage:"
                
                # Use professional keyboard factory for better layout
                from services.keyboards_factory import get_keyboard_factory
                post_data = [
                    {
                        'id': post.id,
                        'title': f"{'✅' if post.is_sent else '⏳'} {'🗳️' if post.voting_allowed else '🚫'} {post.title[:30]}{'...' if len(post.title) > 30 else ''}"
                    }
                    for post in posts
                ]
                keyboard = get_keyboard_factory().create_post_management_keyboard(post_data)
            
            await query.edit_message_text(
                text,
                parse_mode='Markdown',
                reply_markup=keyboard
            )
            
    except Exception as e:
        logger.error(f"Error in manage_posts_command: {e}")
        await query.answer("❌ An error occurred")


async def send_post_now(update: Update, context: ContextTypes.DEFAULT_TYPE, post_id: int) -> None:
    """Send a post immediately to the channel."""
    try:
        # Import BOT_USERNAME for deep links
        try:
            from settings import BOT_USERNAME
        except ImportError:
            BOT_USERNAME = None
            
        query = update.callback_query
        
        with get_db_session() as db:
            # Load post with vote_buttons relationship
            post = db.query(Post).options(joinedload(Post.vote_buttons)).filter(Post.id == post_id).first()
            if not post:
                await query.answer("❌ Post not found.")
                return
            
            if post.is_sent:
                await query.answer("⚠️ Post is already sent.")
                return
            
            # Get channel info
            channel = db.query(Channel).filter(
                Channel.id == post.channel_id,
                Channel.is_active == True,
                Channel.for_post_creation == True
            ).first()
            if not channel:
                await query.answer("❌ Channel not found.")
                return
            
            # Create vote buttons for the post that directly start voting (arranged in 2 columns)
            buttons_rows: List[List[InlineKeyboardButton]] = []
            current_row: List[InlineKeyboardButton] = []

            for button in post.vote_buttons:
                # Deep link voting button - when clicked, redirects to bot with voting context
                # Use the same format as confirm_add_voting_callback: vote_{button_id}_p_{message_id}
                btn = InlineKeyboardButton(
                    f"{button.label} ({button.total_votes})",
                    url=f"https://t.me/{BOT_USERNAME}?start=vote_{button.id}_p_{post.chat_message_id or 0}"
                )
                current_row.append(btn)
                if len(current_row) == 2:
                    buttons_rows.append(current_row)
                    current_row = []

            if current_row:
                buttons_rows.append(current_row)

            reply_markup = InlineKeyboardMarkup(buttons_rows) if buttons_rows else None
            
            # Send the post to the channel
            try:
                # Handle media content properly
                media_match = re.match(r"^\[\[MEDIA:(photo|video|document):([\w-]+)\]\]\n(.*)$", post.content, re.DOTALL)
                if media_match:
                    media_type, file_id, caption = media_match.groups()
                    if media_type == 'photo':
                        sent_message = await context.bot.send_photo(
                            chat_id=channel.telegram_chat_id,
                            photo=file_id,
                            caption=caption,
                            parse_mode=post.parse_mode or 'Markdown',
                            disable_notification=post.disable_notification,
                            reply_markup=reply_markup
                        )
                    elif media_type == 'video':
                        sent_message = await context.bot.send_video(
                            chat_id=channel.telegram_chat_id,
                            video=file_id,
                            caption=caption,
                            parse_mode=post.parse_mode or 'Markdown',
                            disable_notification=post.disable_notification,
                            reply_markup=reply_markup
                        )
                    else:
                        sent_message = await context.bot.send_document(
                            chat_id=channel.telegram_chat_id,
                            document=file_id,
                            caption=caption,
                            parse_mode=post.parse_mode or 'Markdown',
                            disable_notification=post.disable_notification,
                            reply_markup=reply_markup
                        )
                else:
                    sent_message = await context.bot.send_message(
                        chat_id=channel.telegram_chat_id,
                        text=post.content,
                        parse_mode=post.parse_mode or 'Markdown',
                        disable_web_page_preview=post.disable_web_preview,
                        disable_notification=post.disable_notification,
                        reply_markup=reply_markup
                    )
                
                # Update post status
                post.is_sent = True
                post.sent_at = datetime.now()
                post.chat_message_id = sent_message.message_id
                db.commit()
                
                await query.answer("✅ Post sent successfully!")
                
                # Update the manage posts view
                await manage_posts_command(update, context)
                
            except TelegramError as e:
                logger.error(f"Failed to send post to channel: {e}")
                await query.answer("❌ Failed to send post. Check bot permissions in channel.")
                
    except Exception as e:
        logger.error(f"Error in send post now: {e}")
        try:
            await update.callback_query.answer("❌ An error occurred.")
        except Exception:
            pass


def make_callback_key(post_id: int, button_index: int) -> str:
    """Generate a unique callback key for vote buttons."""
    import secrets
    return f"vote_{post_id}_{button_index}_{secrets.token_hex(4)}"


@require_role("admin")
async def fix_post_message_id_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Fix posts that are missing chat_message_id."""
    try:
        message = update.message
        if not message or not message.reply_to_message or not getattr(message.reply_to_message, 'forward_origin', None):
            await message.reply_text(
                "📌 Usage:\n\n1) Go to the channel\n2) Forward the target post here\n3) Reply to that forwarded message and send /fix_post_id",
                parse_mode='Markdown'
            )
            return

        fwd = message.reply_to_message.forward_origin
        fwd_chat = getattr(fwd, 'chat', None)
        if not fwd_chat or getattr(fwd_chat, 'type', None) != 'channel':
            await message.reply_text("❌ The replied message is not a forwarded channel post.")
            return

        channel_id = fwd_chat.id
        message_id = getattr(message.reply_to_message, 'forward_origin', None).message_id if getattr(message.reply_to_message, 'forward_origin', None) else None

        if not message_id:
            await message.reply_text("❌ Could not get message ID from forwarded message.")
            return

        # Find the post in the database and update its chat_message_id
        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.telegram_chat_id == channel_id).first()
            if not channel:
                await message.reply_text("❌ This channel is not managed by the bot.")
                return

            # Try to find a post that matches this message
            post = db.query(Post).filter(
                Post.channel_id == channel.id,
                Post.chat_message_id == message_id
            ).first()

            if post:
                await message.reply_text(f"✅ Post {post.id} already has the correct chat_message_id ({message_id}).")
                return

            # Look for posts without chat_message_id
            posts_without_message_id = db.query(Post).filter(
                Post.channel_id == channel.id,
                Post.chat_message_id.is_(None)
            ).all()

            if not posts_without_message_id:
                await message.reply_text("❌ No posts found without chat_message_id in this channel.")
                return

            # Update the most recent post without chat_message_id
            post_to_update = posts_without_message_id[0]  # Take the first one
            post_to_update.chat_message_id = message_id
            db.commit()

            await message.reply_text(
                f"✅ Updated post {post_to_update.id} with chat_message_id {message_id}.\n"
                f"Title: {post_to_update.title[:50]}..."
            )

    except Exception as e:
        logger.error(f"Error in fix_post_message_id_command: {e}")
        await message.reply_text("❌ Error occurred while fixing post message ID.")
