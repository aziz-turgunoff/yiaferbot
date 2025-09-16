"""
Utility functions for the Telegram Voting Bot.
"""
import json
import logging
import logging.handlers
import os
import secrets
import functools
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any, Callable, Union

from telegram import Update
from telegram.ext import ContextTypes
from telegram.error import TelegramError

try:
    from models import User, Channel, Post, VoteButton, Vote, PendingVote, VotingSet, FailedAttempt, SecuritySettings, Settings
    from db import get_db_session
    try:
        from settings import BOT_USERNAME
    except ImportError:
        BOT_USERNAME = None
except ImportError:
    from .models import User, Channel, Post, VoteButton, Vote, PendingVote, VotingSet, FailedAttempt, SecuritySettings, Settings
    from .db import get_db_session
    try:
        from .settings import BOT_USERNAME
    except ImportError:
        BOT_USERNAME = None

# Set up logging
logger = logging.getLogger(__name__)

def setup_logging(
    log_level: str = "INFO",
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    log_file: str = "logs/bot.log",
    log_http_file: str = "logs/http.log",
    terminal_output: str = "QUIET"
) -> None:
    """
    Set up user-friendly logging configuration.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_format: Format string for log messages
        log_file: Path to main log file
        log_http_file: Path to HTTP request log file
        terminal_output: Terminal output level (QUIET, INFO, DEBUG)
    """
    # Create logs directory if it doesn't exist
    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    
    # Configure root logger
    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format=log_format,
        handlers=[
            logging.handlers.RotatingFileHandler(
                log_file, maxBytes=10*1024*1024, backupCount=5, encoding="utf-8"
            )
        ]
    )
    
    # Configure HTTP request logging
    http_logger = logging.getLogger("httpx")
    http_handler = logging.handlers.RotatingFileHandler(
        log_http_file, maxBytes=5*1024*1024, backupCount=3, encoding="utf-8"
    )
    http_handler.setFormatter(logging.Formatter(log_format))
    http_logger.addHandler(http_handler)
    http_logger.setLevel(logging.INFO)
    
    # Configure terminal output
    if terminal_output != "QUIET":
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(logging.Formatter(log_format))
        logging.getLogger().addHandler(console_handler)
        
        if terminal_output == "INFO":
            console_handler.setLevel(logging.INFO)
        elif terminal_output == "DEBUG":
            console_handler.setLevel(logging.DEBUG)
    
    logger.info(f"Logging configured: level={log_level}, file={log_file}, terminal={terminal_output}")

def require_role(required_role: str) -> Callable:
    """
    Decorator factory for handlers that require specific user roles.
    
    This decorator checks if the user has the required role before executing
    the handler. If the user doesn't have permission, it sends an "unauthorized"
    message and returns early.
    
    Args:
        required_role: The required role ("admin", "superadmin", or "user")
        
    Returns:
        Callable: Decorated function with role checking
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
            try:
                user = update.effective_user
                if not user:
                    logger.warning("No effective user in update")
                    # Handle both message and callback query
                    if hasattr(update, 'message') and update.message:
                        await update.message.reply_text("❌ User not found")
                    elif hasattr(update, 'callback_query') and update.callback_query:
                        await update.callback_query.answer("❌ User not found", show_alert=True)
                    return
                
                # Check role based on requirement
                if required_role == "admin":
                    if not is_admin(user.id):
                        logger.warning(f"User {user.id} attempted to access admin function without permission")
                        # Handle both message and callback query
                        if hasattr(update, 'message') and update.message:
                            await update.message.reply_text("❌ You don't have admin permissions.")
                        elif hasattr(update, 'callback_query') and update.callback_query:
                            await update.callback_query.answer("❌ You don't have admin permissions.", show_alert=True)
                        return
                elif required_role == "superadmin":
                    if not is_superadmin(user.id):
                        logger.warning(f"User {user.id} attempted to access superadmin function without permission")
                        # Handle both message and callback query
                        if hasattr(update, 'message') and update.message:
                            await update.message.reply_text("❌ You don't have superadmin permissions.")
                        elif hasattr(update, 'callback_query') and update.callback_query:
                            await update.callback_query.answer("❌ You don't have superadmin permissions.", show_alert=True)
                        return
                elif required_role == "user":
                    # All authenticated users can access user functions
                    pass
                else:
                    logger.error(f"Invalid required role: {required_role}")
                    # Handle both message and callback query
                    if hasattr(update, 'message') and update.message:
                        await update.message.reply_text("❌ Invalid role requirement.")
                    elif hasattr(update, 'callback_query') and update.callback_query:
                        await update.callback_query.answer("❌ Invalid role requirement.", show_alert=True)
                    return
                
                # Execute the original function
                return await func(update, context, *args, **kwargs)
                        
            except Exception as e:
                logger.error(f"Error in role decorator for {func.__name__}: {e}")
                try:
                    # Handle both message and callback query
                    if hasattr(update, 'message') and update.message:
                        await update.message.reply_text("❌ An error occurred. Please try again later.")
                    elif hasattr(update, 'callback_query') and update.callback_query:
                        await update.callback_query.answer("❌ An error occurred. Please try again later.", show_alert=True)
                except Exception:
                    pass
                return
        
        return wrapper
    return decorator

def is_admin(user_id: int) -> bool:
    """Check if a user has admin role."""
    try:
        # First check environment variables
        try:
            from settings import ADMIN_IDS, SUPERADMIN_IDS
            if user_id in ADMIN_IDS or user_id in SUPERADMIN_IDS:
                return True
        except ImportError:
            pass
        
        # Then check database
        with get_db_session() as db:
            user = db.query(User).filter(User.telegram_id == user_id).first()
            return user and user.role in ["admin", "superadmin"]
    except Exception as e:
        logger.error(f"Error checking admin status for user {user_id}: {e}")
        return False

def is_superadmin(user_id: int) -> bool:
    """Check if a user has superadmin role."""
    try:
        # First check environment variables
        try:
            from settings import SUPERADMIN_IDS
            if user_id in SUPERADMIN_IDS:
                return True
        except ImportError:
            pass
        
        # Then check database
        with get_db_session() as db:
            user = db.query(User).filter(User.telegram_id == user_id).first()
            return user and user.role == "superadmin"
    except Exception as e:
        logger.error(f"Error checking superadmin status for user {user_id}: {e}")
        return False

def gen_6_digit_code() -> str:
    """
    Generate a random 6-digit verification code.
    
    Returns:
        str: 6-digit code as string
    """
    return f"{secrets.randbelow(900000) + 100000}"

def make_callback_key(post_id: int, button_index: int) -> str:
    """
    Generate a unique callback key for vote buttons.
    
    Args:
        post_id: ID of the post
        button_index: Index of the button (1-based)
        
    Returns:
        str: Unique callback key
    """
    return f"vote_{post_id}_{button_index}_{secrets.token_hex(4)}"

async def check_subscriptions(application, user_id: int, channel_identifiers: List[Union[int, str]]) -> Dict[Union[int, str], bool]:
    """
    Check if a user is subscribed to specified channels.
    
    Args:
        application: Bot application instance
        user_id: Telegram user ID
        channel_identifiers: List of channel chat IDs or usernames to check
        
    Returns:
        Dict[Union[int, str], bool]: Mapping of channel identifier to subscription status
    """
    results = {}
    
    try:
        for channel_identifier in channel_identifiers:
            try:
                # Try to get chat member using the identifier
                member = await application.bot.get_chat_member(chat_id=channel_identifier, user_id=user_id)
                results[channel_identifier] = member.status in ['member', 'administrator', 'creator']
                logger.info(f"Subscription check for user {user_id} in {channel_identifier}: {results[channel_identifier]}")
            except TelegramError as e:
                logger.warning(f"Could not check subscription for user {user_id} in channel {channel_identifier}: {e}")
                results[channel_identifier] = False
            except Exception as e:
                logger.error(f"Error checking subscriptions for user {user_id} in {channel_identifier}: {e}")
                results[channel_identifier] = False
    except Exception as e:
        logger.error(f"Error checking subscriptions for user {user_id}: {e}")
        # Return all False if there's an error
        results = {channel_identifier: False for channel_identifier in channel_identifiers}
    
    return results

def check_rate_limit(telegram_id: int, action_type: str, max_attempts: int = 5, window_minutes: int = 10) -> bool:
    """
    Check if a user has exceeded rate limits for a specific action.
    
    Args:
        telegram_id: Telegram user ID
        action_type: Type of action being rate limited
        max_attempts: Maximum attempts allowed in the time window
        window_minutes: Time window in minutes
        
    Returns:
        bool: True if rate limit exceeded, False otherwise
    """
    try:
        with get_db_session() as db:
            # Clean up expired failed attempts
            cleanup_expired_failed_attempts()
            
            # Count recent attempts
            cutoff_time = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
            recent_attempts = db.query(FailedAttempt).filter(
                FailedAttempt.telegram_id == telegram_id,
                FailedAttempt.attempt_type == action_type,
                FailedAttempt.created_at >= cutoff_time
            ).count()
            
            return recent_attempts >= max_attempts
            
    except Exception as e:
        logger.error(f"Error checking rate limit for user {telegram_id}: {e}")
        # If we can't check, allow the action (fail open)
        return False

def record_failed_attempt(telegram_id: int, attempt_type: str, details: str = None) -> None:
    """
    Record a failed attempt for rate limiting and security monitoring.
    
    Args:
        telegram_id: Telegram user ID
        attempt_type: Type of failed attempt
        details: Additional details about the attempt
    """
    try:
        with get_db_session() as db:
            failed_attempt = FailedAttempt(
                telegram_id=telegram_id,
                attempt_type=attempt_type,
                details=details,
                created_at=datetime.now(timezone.utc)
            )
            db.add(failed_attempt)
            db.commit()
            logger.info(f"Recorded failed attempt: user={telegram_id}, type={attempt_type}, details={details}")
    except Exception as e:
        logger.error(f"Error recording failed attempt: {e}")

def cleanup_expired_failed_attempts() -> None:
    """Clean up expired failed attempts older than 24 hours."""
    try:
        with get_db_session() as db:
            cutoff_time = datetime.now(timezone.utc) - timedelta(hours=24)
            expired_attempts = db.query(FailedAttempt).filter(
                FailedAttempt.created_at < cutoff_time
            ).all()
            
            for attempt in expired_attempts:
                db.delete(attempt)
            
            if expired_attempts:
                db.commit()
                logger.info(f"Cleaned up {len(expired_attempts)} expired failed attempts")
            
    except Exception as e:
        logger.error(f"Error cleaning up expired failed attempts: {e}")

def cleanup_expired_pending_votes() -> None:
    """Clean up expired pending votes older than 10 minutes."""
    try:
        with get_db_session() as db:
            cutoff_time = datetime.now(timezone.utc) - timedelta(minutes=10)
            expired_pending = db.query(PendingVote).filter(
                PendingVote.created_at < cutoff_time
            ).all()
            
            for pending in expired_pending:
                db.delete(pending)
            
            if expired_pending:
                db.commit()
                logger.info(f"Cleaned up {len(expired_pending)} expired pending votes")
            
    except Exception as e:
        logger.error(f"Error cleaning up expired pending votes: {e}")

def create_pending_vote(user_id: int, post_id: int, button_id: int, code: str) -> bool:
    """
    Create a pending vote with verification code.
    
    Args:
        user_id: User ID
        post_id: Post ID
        button_id: Button ID
        code: Verification code
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        with get_db_session() as db:
            # Check if user already has a pending vote for this post
            existing_pending = db.query(PendingVote).filter(
                PendingVote.user_id == user_id,
                PendingVote.post_id == post_id
            ).first()
            
            if existing_pending:
                # Update existing pending vote
                existing_pending.vote_button_id = button_id
                existing_pending.code = code
                existing_pending.created_at = datetime.now(timezone.utc)
                existing_pending.expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
            else:
                # Create new pending vote
                pending_vote = PendingVote(
                    user_id=user_id,
                    post_id=post_id,
                    vote_button_id=button_id,
                    code=code,
                    created_at=datetime.now(timezone.utc),
                    expires_at=datetime.now(timezone.utc) + timedelta(minutes=10)
                )
                db.add(pending_vote)
            
            db.commit()
            logger.info(f"Created/updated pending vote: user={user_id}, post={post_id}, button={button_id}")
            return True
            
    except Exception as e:
        logger.error(f"Error creating pending vote: {e}")
        return False

def check_vote_permissions(user_id: int, post_id: int, allow_vote_changes: bool) -> tuple[bool, str, Optional[int]]:
    """
    Check if a user can vote on a post.
    
    Args:
        user_id: User ID
        post_id: Post ID
        allow_vote_changes: Whether the post allows vote changes
        
    Returns:
        tuple: (can_vote, error_message, existing_vote_id)
    """
    try:
        with get_db_session() as db:
            # Check if user already voted
            existing_vote = db.query(Vote).filter(
                Vote.user_id == user_id,
                Vote.post_id == post_id,
                Vote.revoked == False
            ).first()
            
            if existing_vote:
                if allow_vote_changes:
                    return True, "Vote change allowed", existing_vote.id
                else:
                    return False, "You have already voted on this post and vote changes are not allowed", existing_vote.id
            
            return True, "Can vote", None
            
    except Exception as e:
        logger.error(f"Error checking vote permissions: {e}")
        return False, "Error checking vote permissions", None

def update_vote_counts(post_id: Optional[int] = None) -> bool:
    """Update vote counts. If post_id is provided, update only that post; otherwise update all posts."""
    try:
        with get_db_session() as db:
            target_posts = (
                db.query(Post).filter(Post.id == post_id).all() if post_id is not None
                else db.query(Post).all()
            )
            
            for post in target_posts:
                # Count total votes for this post
                total_votes = db.query(Vote).filter(
                    Vote.post_id == post.id,
                    Vote.revoked == False
                ).count()
                
                # Update vote button counts
                buttons = db.query(VoteButton).filter(VoteButton.post_id == post.id).all()
                for button in buttons:
                    button_votes = db.query(Vote).filter(
                        Vote.vote_button_id == button.id,
                        Vote.revoked == False
                    ).count()
                    button.total_votes = button_votes
                
                db.commit()
                logger.info(f"Updated vote counts for post {post.id}: total={total_votes}")
            
            return True
                
    except Exception as e:
        logger.error(f"Error updating vote counts: {e}")
        return False


def refresh_channel_post_keyboard(application, post_id: int) -> bool:
    """Rebuild and update the channel post inline keyboard with latest counts."""
    try:
        with get_db_session() as db:
            post = db.query(Post).filter(Post.id == post_id).first()
            if not post:
                logger.warning(f"Post {post_id} not found")
                return False
                
            if not post.chat_message_id:
                logger.warning(f"Post {post_id} missing chat_message_id. Post details: channel_id={post.channel_id}, is_sent={post.is_sent}, sent_at={post.sent_at}")
                logger.error(f"Post {post_id} has no chat_message_id. This post was likely created but never sent to the channel, or the message_id was not saved properly.")
                logger.error(f"To fix this, you need to either:")
                logger.error(f"1. Send the post to the channel first, or")
                logger.error(f"2. Manually set the chat_message_id in the database")
                logger.error(f"3. Use the /fix_post_id command to fix this post")
                return False
                    
            channel = db.query(Channel).filter(Channel.id == post.channel_id).first()
            if not channel:
                logger.warning(f"Channel for post {post_id} not found")
                return False

            # Ensure counts are current by updating them first
            update_vote_counts(post_id)

            # Re-query buttons to get updated counts
            buttons = db.query(VoteButton).filter(VoteButton.post_id == post_id).all()
            logger.info(f"Refreshing keyboard for post {post_id} with {len(buttons)} buttons")

            # Build keyboard with 2 columns layout
            from telegram import InlineKeyboardButton, InlineKeyboardMarkup
            flat_buttons = []
            for button in buttons:
                label = f"{button.label} ({button.total_votes})"
                if BOT_USERNAME and post.chat_message_id:
                    url = f"https://t.me/{BOT_USERNAME}?start=vote_{button.id}_p_{post.chat_message_id}"
                    flat_buttons.append(InlineKeyboardButton(label, url=url))
                else:
                    flat_buttons.append(InlineKeyboardButton(label, callback_data=button.callback_key))

            keyboard_rows = [flat_buttons[i:i+2] for i in range(0, len(flat_buttons), 2)]

            reply_markup = InlineKeyboardMarkup(keyboard_rows) if keyboard_rows else None

            # Create a simple task to update the keyboard
            # This is the most reliable approach for async contexts
            try:
                application.create_task(application.bot.edit_message_reply_markup(
                    chat_id=channel.telegram_chat_id,
                    message_id=post.chat_message_id,
                    reply_markup=reply_markup
                ))
                logger.info(f"Successfully queued keyboard update for post {post_id}")
                return True
            except Exception as e:
                logger.error(f"Failed to queue keyboard update for post {post_id}: {e}")
                return False
    except Exception as e:
        logger.error(f"Error refreshing post keyboard for post {post_id}: {e}")
        return False


def fix_post_chat_message_id(post_id: int, message_id: int) -> bool:
    """Fix a post's chat_message_id manually."""
    try:
        with get_db_session() as db:
            post = db.query(Post).filter(Post.id == post_id).first()
            if not post:
                logger.error(f"Post {post_id} not found")
                return False
            
            post.chat_message_id = message_id
            db.commit()
            logger.info(f"Successfully fixed post {post_id} with chat_message_id {message_id}")
            return True
    except Exception as e:
        logger.error(f"Error fixing post {post_id} chat_message_id: {e}")
        return False

def votes_to_csv(post_id: Optional[int] = None) -> Optional[str]:
    """
    Export votes to CSV format.
    
    Args:
        post_id: Optional post ID to filter votes
        
    Returns:
        str: CSV content or None if error
    """
    try:
        from io import StringIO
        import csv
        
        output = StringIO()
        writer = csv.writer(output, delimiter=';')
        
        # Write header
        writer.writerow(['User ID', 'Username', 'First Name', 'Last Name', 'Button Label', 'Vote Time'])
        
        with get_db_session() as db:
            query = db.query(Vote, User, VoteButton).join(User, Vote.user_id == User.id).join(VoteButton, Vote.vote_button_id == VoteButton.id)
            
            if post_id:
                query = query.filter(Vote.post_id == post_id)
            
            votes = query.filter(Vote.revoked == False).all()
            
            for vote, user, button in votes:
                if user and button:
                    writer.writerow([
                        user.telegram_id,
                        user.username or '',
                        user.first_name or '',
                        user.last_name or '',
                        button.label,
                        vote.created_at.strftime('%Y-%m-%d %H:%M:%S') if vote.created_at else ''
                    ])
            
            return output.getvalue()
            
    except Exception as e:
        logger.error(f"Error exporting votes to CSV: {e}")
        return None

def analytics_to_csv(channel_id: Optional[int] = None) -> Optional[str]:
    """
    Export analytics data to CSV format.
    
    Args:
        channel_id: Optional channel ID to filter data
        
    Returns:
        str: CSV content or None if error
    """
    try:
        from io import StringIO
        import csv
        
        output = StringIO()
        writer = csv.writer(output, delimiter=';')
        
        with get_db_session() as db:
            if channel_id:
                # Channel-specific analytics
                channel = db.query(Channel).filter(Channel.id == channel_id).first()
                if not channel:
                    return None
                
                posts = db.query(Post).filter(Post.channel_id == channel_id).all()
                writer.writerow(['Post ID', 'Title', 'Channel', 'Voting Allowed', 'Total Votes', 'Created', 'Status'])
                
                # Write data
                for post in posts:
                    # Count votes for this post
                    vote_count = db.query(Vote).filter(
                        Vote.post_id == post.id,
                        Vote.revoked == False
                    ).count()
                    
                    writer.writerow([
                        post.id,
                        post.title[:50] + '...' if len(post.title) > 50 else post.title,
                        channel.title,
                        'Yes' if post.voting_allowed else 'No',
                        vote_count,
                        post.created_at.strftime('%Y-%m-%d %H:%M:%S') if post.created_at else None,
                        'Sent' if post.is_sent else 'Draft'
                    ])
            else:
                # Overall analytics
                posts = db.query(Post).all()
                writer.writerow(['Post ID', 'Title', 'Channel', 'Voting Allowed', 'Total Votes', 'Created', 'Status'])
                
                # Write data
                for post in posts:
                    # Count votes for this post
                    vote_count = db.query(Vote).filter(
                        Vote.post_id == post.id,
                        Vote.revoked == False
                    ).count()
                    
                    # Get channel info
                    post_channel = db.query(Channel).filter(Channel.id == post.channel_id).first()
                    channel_name = post_channel.title if post_channel else 'Unknown'
                    
                    writer.writerow([
                        post.id,
                        post.title[:50] + '...' if len(post.title) > 50 else post.title,
                        channel_name,
                        'Yes' if post.voting_allowed else 'No',
                        vote_count,
                        post.created_at.strftime('%Y-%m-%d %H:%M:%S') if post.created_at else None,
                        'Sent' if post.is_sent else 'Draft'
                    ])
            
            return output.getvalue()
            
    except Exception as e:
        logger.error(f"Error exporting analytics to CSV: {e}")
        return None

def create_voting_set(name: str, description: str, buttons: List[str], created_by: int) -> Optional[VotingSet]:
    """
    Create a new voting set.
    
    Args:
        name: Voting set name
        description: Voting set description
        buttons: List of button labels
        created_by: User ID who created the set
        
    Returns:
        VotingSet: Created voting set, or None if error
    """
    try:
        with get_db_session() as db:
            voting_set = VotingSet(
                name=name,
                description=description,
                buttons=json.dumps(buttons),
                created_by=created_by,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
            
            db.add(voting_set)
            db.commit()
            
            logger.info(f"Created voting set: {name} with {len(buttons)} buttons")
            return voting_set
        
    except Exception as e:
        logger.error(f"Error creating voting set: {e}")
        return None

def get_voting_set_buttons(voting_set_id: int) -> List[str]:
    """
    Get button labels from a voting set.
    
    Args:
        voting_set_id: Voting set ID
        
    Returns:
        List[str]: List of button labels
    """
    try:
        with get_db_session() as db:
            voting_set = db.query(VotingSet).filter(VotingSet.id == voting_set_id).first()
            if voting_set:
                return voting_set.get_buttons()
            return []
    except Exception as e:
        logger.error(f"Error getting voting set buttons: {e}")
        return []

def get_channel_settings(channel_id: int) -> Optional[Settings]:
    """
    Get channel-specific settings, falling back to global settings.
    
    Args:
        channel_id: Channel ID
        
    Returns:
        Settings: Channel settings or global settings if none exist
    """
    try:
        with get_db_session() as db:
            # Try to get channel-specific settings
            channel_settings = db.query(Settings).filter(
                Settings.channel_id == channel_id
            ).first()
            
            if channel_settings:
                return channel_settings
            
            # Fall back to global settings
            global_settings = db.query(Settings).filter(
                Settings.channel_id.is_(None)
            ).first()
            
            return global_settings
            
    except Exception as e:
        logger.error(f"Error getting channel settings for channel {channel_id}: {e}")
        return None

def validate_forwarded_message(message) -> bool:
    """
    Validate if a forwarded message can be used for voting.
    
    Args:
        message: Telegram message object
        
    Returns:
        bool: True if valid, False otherwise
    """
    try:
        # Check if message is forwarded
        if not message.forward_from_chat:
            return False
        
        # Check if it's from a channel
        if message.forward_from_chat.type != 'channel':
            return False
        
        # Check if bot is admin in the channel
        bot_member = message.bot.get_chat_member(
            chat_id=message.forward_from_chat.id,
            user_id=message.bot.id
        )
        
        return bot_member.status in ['administrator', 'creator']
            
    except Exception as e:
        logger.error(f"Error validating forwarded message: {e}")
        return False

def export_data_backup() -> Optional[Dict[str, Any]]:
    """
    Export all bot data for backup.
        
    Returns:
        Dict: Backup data or None if error
    """
    try:
        with get_db_session() as db:
            backup_data = {}
            
            # Export users
            users = db.query(User).all()
            backup_data['users'] = [
                {
                    'id': user.id,
                    'telegram_id': user.telegram_id,
                    'username': user.username,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'role': user.role,
                    'created_at': user.created_at.isoformat() if user.created_at else None
                }
                for user in users
            ]
            
            # Export channels
            channels = db.query(Channel).all()
            backup_data['channels'] = [
                {
                    'id': channel.id,
                    'telegram_chat_id': channel.telegram_chat_id,
                    'title': channel.title,
                    'username': channel.username,
                    'created_by': channel.created_by,
                    'created_at': channel.created_at.isoformat() if channel.created_at else None
                }
                for channel in channels
            ]
            
            # Export voting sets
            voting_sets = db.query(VotingSet).all()
            backup_data['voting_sets'] = [
                {
                    'id': voting_set.id,
                    'name': voting_set.name,
                    'description': voting_set.description,
                    'buttons': voting_set.buttons,
                    'created_by': voting_set.created_by,
                    'created_at': voting_set.created_at.isoformat() if voting_set.created_at else None,
                    'updated_at': voting_set.updated_at.isoformat() if voting_set.updated_at else None
                }
                for voting_set in voting_sets
            ]
            
            # Export posts
            posts = db.query(Post).all()
            backup_data['posts'] = [
                {
                    'id': post.id,
                    'channel_id': post.channel_id,
                    'title': post.title,
                    'content': post.content,
                    'parse_mode': post.parse_mode,
                    'voting_allowed': post.voting_allowed,
                    'allow_vote_changes': post.allow_vote_changes,
                    'voting_set_id': post.voting_set_id,
                    'created_by': post.created_by,
                    'created_at': post.created_at.isoformat() if post.created_at else None,
                    'is_sent': post.is_sent,
                    'sent_at': post.sent_at.isoformat() if post.sent_at else None
                }
                for post in posts
            ]
            
            # Export vote buttons
            vote_buttons = db.query(VoteButton).all()
            backup_data['vote_buttons'] = [
                {
                    'id': button.id,
                    'post_id': button.post_id,
                    'label': button.label,
                    'callback_key': button.callback_key,
                    'total_votes': button.total_votes
                }
                for button in vote_buttons
            ]
            
            # Export votes
            votes = db.query(Vote).all()
            backup_data['votes'] = [
                {
                    'id': vote.id,
                    'user_id': vote.user_id,
                    'post_id': vote.post_id,
                    'vote_button_id': vote.vote_button_id,
                    'code': vote.code,
                    'created_at': vote.created_at.isoformat() if vote.created_at else None,
                    'revoked': vote.revoked,
                    'revoked_at': vote.revoked_at.isoformat() if vote.revoked_at else None
                }
                for vote in votes
            ]
            
            # Export settings
            settings = db.query(Settings).all()
            backup_data['settings'] = [
                {
                    'id': setting.id,
                    'channel_id': setting.channel_id,
                    'parse_mode': setting.parse_mode,
                    'disable_web_page_preview': setting.disable_web_page_preview,
                    'disable_notification': setting.disable_notification,
                    'default_voting_buttons': setting.default_voting_buttons,
                    'created_by': setting.created_by,
                    'created_at': setting.created_at.isoformat() if setting.created_at else None
                }
                for setting in settings
            ]
            
            logger.info("Data backup exported successfully")
            return backup_data
            
    except Exception as e:
        logger.error(f"Error exporting data backup: {e}")
        return None

def import_data_backup(backup_data: Dict[str, Any]) -> bool:
    """
    Import data from backup.
    
    Args:
        backup_data: Backup data dictionary
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        with get_db_session() as db:
            # Import users
            for user_data in backup_data.get('users', []):
                user = User(
                    id=user_data['id'],
                    telegram_id=user_data['telegram_id'],
                    username=user_data['username'],
                    first_name=user_data['first_name'],
                    last_name=user_data['last_name'],
                    role=user_data['role'],
                    created_at=datetime.fromisoformat(user_data['created_at']) if user_data['created_at'] else datetime.now(timezone.utc)
                )
                db.add(user)
            
            # Import channels
            for channel_data in backup_data.get('channels', []):
                channel = Channel(
                    id=channel_data['id'],
                    telegram_chat_id=channel_data['telegram_chat_id'],
                    title=channel_data['title'],
                    username=channel_data['username'],
                    created_by=channel_data['created_by'],
                    created_at=datetime.fromisoformat(channel_data['created_at']) if channel_data['created_at'] else datetime.now(timezone.utc)
                )
                db.add(channel)
            
            # Import voting sets
            for voting_set_data in backup_data.get('voting_sets', []):
                voting_set = VotingSet(
                    id=voting_set_data['id'],
                    name=voting_set_data['name'],
                    description=voting_set_data['description'],
                    buttons=voting_set_data['buttons'],
                    created_by=voting_set_data['created_by'],
                    created_at=datetime.fromisoformat(voting_set_data['created_at']) if voting_set_data['created_at'] else datetime.now(timezone.utc),
                    updated_at=datetime.fromisoformat(voting_set_data['updated_at']) if voting_set_data['updated_at'] else datetime.now(timezone.utc)
                )
                db.add(voting_set)
            
            # Import posts
            for post_data in backup_data.get('posts', []):
                post = Post(
                    id=post_data['id'],
                    channel_id=post_data['channel_id'],
                    title=post_data['title'],
                    content=post_data['content'],
                    parse_mode=post_data['parse_mode'],
                    voting_allowed=post_data['voting_allowed'],
                    allow_vote_changes=post_data['allow_vote_changes'],
                    voting_set_id=post_data.get('voting_set_id'),
                    created_by=post_data['created_by'],
                    created_at=datetime.fromisoformat(post_data['created_at']) if post_data['created_at'] else datetime.now(timezone.utc),
                    is_sent=post_data['is_sent'],
                    sent_at=datetime.fromisoformat(post_data['sent_at']) if post_data['sent_at'] else None
                )
                db.add(post)
            
            # Import vote buttons
            for button_data in backup_data.get('vote_buttons', []):
                button = VoteButton(
                    id=button_data['id'],
                    post_id=button_data['post_id'],
                    label=button_data['label'],
                    callback_key=button_data['callback_key'],
                    total_votes=button_data['total_votes']
                )
                db.add(button)
            
            # Import votes
            for vote_data in backup_data.get('votes', []):
                vote = Vote(
                    id=vote_data['id'],
                    user_id=vote_data['user_id'],
                    post_id=vote_data['post_id'],
                    vote_button_id=vote_data['vote_button_id'],
                    code=vote_data['code'],
                    created_at=datetime.fromisoformat(vote_data['created_at']) if vote_data['created_at'] else datetime.now(timezone.utc),
                    revoked=vote_data['revoked'],
                    revoked_at=datetime.fromisoformat(vote_data['revoked_at']) if vote_data['revoked_at'] else None
                )
                db.add(vote)
            
            # Import settings
            for setting_data in backup_data.get('settings', []):
                setting = Settings(
                    id=setting_data['id'],
                    channel_id=setting_data['channel_id'],
                    parse_mode=setting_data['parse_mode'],
                    disable_web_page_preview=setting_data['disable_web_page_preview'],
                    disable_notification=setting_data['disable_notification'],
                    default_voting_buttons=setting_data['default_voting_buttons'],
                    created_by=setting_data['created_by'],
                    created_at=datetime.fromisoformat(setting_data['created_at']) if setting_data['created_at'] else datetime.now(timezone.utc)
                )
                db.add(setting)
            
            db.commit()
            logger.info("Successfully imported data backup")
            return True
        
    except Exception as e:
        logger.error(f"Error importing data backup: {e}")
        return False
