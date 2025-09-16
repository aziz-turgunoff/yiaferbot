"""
Security monitoring and failed attempt tracking handlers.
"""

import logging
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from .base import (
    _reply_text, get_db_session, is_admin, require_role
)

# Import models and utility functions from the main modules
try:
    from ...models import FailedAttempt, SecuritySettings
    from ...utils import cleanup_expired_failed_attempts
except ImportError:
    from models import FailedAttempt, SecuritySettings
    from utils import cleanup_expired_failed_attempts

logger = logging.getLogger(__name__)


@require_role("admin")
async def security_monitor_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the /security command."""
    try:
        user = update.effective_user
        if not is_admin(user.id):
            await _reply_text(update, context, "❌ You don't have admin permissions.")
            return

        # Get security statistics
        with get_db_session() as db:
            # Clean up expired attempts first
            cleanup_expired_failed_attempts()
            
            # Get recent failed attempts
            day_ago = datetime.now() - timedelta(days=1)
            week_ago = datetime.now() - timedelta(days=7)
            
            recent_attempts = db.query(FailedAttempt).filter(
                FailedAttempt.created_at >= day_ago
            ).count()
            
            weekly_attempts = db.query(FailedAttempt).filter(
                FailedAttempt.created_at >= week_ago
            ).count()
            
            total_attempts = db.query(FailedAttempt).count()

        text = (
            "🛡️ **Security Monitor**\n\n"
            f"**Failed Attempts:**\n"
            f"• Last 24 hours: {recent_attempts}\n"
            f"• Last 7 days: {weekly_attempts}\n"
            f"• Total (all time): {total_attempts}\n\n"
            "Select an option to view details:"
        )

        keyboard = [
            [InlineKeyboardButton("📊 Recent Attempts", callback_data="security:recent")],
            [InlineKeyboardButton("🚨 Suspicious Activity", callback_data="security:suspicious")],
            [InlineKeyboardButton("⚙️ Security Settings", callback_data="security:settings")],
            [InlineKeyboardButton("🧹 Cleanup Logs", callback_data="security:cleanup")],
            [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]
        ]

        await _reply_text(
            update, context, text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in security monitor command: {e}")
        await _reply_text(update, context, "❌ An error occurred. Please try again.")


async def security_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle security callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data == "security:recent":
            await show_recent_attempts(update, context)
        elif data == "security:suspicious":
            await show_suspicious_activity(update, context)
        elif data == "security:settings":
            await show_security_settings(update, context)
        elif data == "security:cleanup":
            await cleanup_security_logs(update, context)
        elif data == "security:back":
            await security_monitor_command(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in security callback handler: {e}")
        await query.answer("❌ An error occurred")


async def show_recent_attempts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show recent failed attempts."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            # Get recent attempts (last 24 hours)
            day_ago = datetime.now() - timedelta(days=1)
            recent_attempts = db.query(FailedAttempt).filter(
                FailedAttempt.created_at >= day_ago
            ).order_by(FailedAttempt.created_at.desc()).limit(10).all()

        if not recent_attempts:
            text = "📊 **Recent Failed Attempts**\n\nNo failed attempts in the last 24 hours. ✅"
        else:
            text = "📊 **Recent Failed Attempts**\n\nLast 10 attempts:\n\n"
            for attempt in recent_attempts:
                time_str = attempt.created_at.strftime('%H:%M:%S')
                text += f"🕐 {time_str} - {attempt.attempt_type}\n"
                text += f"   User: {attempt.telegram_id}\n"
                text += f"   Details: {attempt.details[:50]}{'...' if len(attempt.details) > 50 else ''}\n\n"

        keyboard = [
            [InlineKeyboardButton("🚨 Suspicious Activity", callback_data="security:suspicious")],
            [InlineKeyboardButton("🔙 Back to Security", callback_data="security:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show recent attempts: {e}")
        await query.answer("❌ An error occurred")


async def show_suspicious_activity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show suspicious activity patterns."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            # Get attempts with high frequency
            hour_ago = datetime.now() - timedelta(hours=1)
            recent_attempts = db.query(FailedAttempt).filter(
                FailedAttempt.created_at >= hour_ago
            ).all()

            # Group by user and attempt type
            user_attempts = {}
            for attempt in recent_attempts:
                key = (attempt.telegram_id, attempt.attempt_type)
                if key not in user_attempts:
                    user_attempts[key] = 0
                user_attempts[key] += 1

            # Find suspicious patterns (more than 5 attempts in 1 hour)
            suspicious = [(user_id, attempt_type, count) for (user_id, attempt_type), count in user_attempts.items() if count > 5]

        if not suspicious:
            text = "🚨 **Suspicious Activity**\n\nNo suspicious activity detected in the last hour. ✅"
        else:
            text = "🚨 **Suspicious Activity Detected**\n\nHigh-frequency attempts:\n\n"
            for user_id, attempt_type, count in suspicious:
                text += f"⚠️ User {user_id}: {count} {attempt_type} attempts\n"

        keyboard = [
            [InlineKeyboardButton("📊 Recent Attempts", callback_data="security:recent")],
            [InlineKeyboardButton("🔙 Back to Security", callback_data="security:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show suspicious activity: {e}")
        await query.answer("❌ An error occurred")


async def show_security_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show security settings."""
    try:
        query = update.callback_query

        # Get security settings using the key-value pattern
        code_ttl = SecuritySettings.get_value('code_ttl_minutes', '10')
        max_attempts = SecuritySettings.get_value('max_code_attempts', '5')
        rate_limit_window = SecuritySettings.get_value('rate_limit_window_minutes', '10')
        max_votes_per_user = SecuritySettings.get_value('max_votes_per_user', '1')
        subscription_check = SecuritySettings.get_value('subscription_check_enabled', 'true')
        vote_change_enabled = SecuritySettings.get_value('vote_change_enabled', 'false')

        text = (
            "⚙️ **Security Settings**\n\n"
            f"**Voting Security:**\n"
            f"• Code TTL (minutes): {code_ttl}\n"
            f"• Max code attempts: {max_attempts}\n"
            f"• Rate limit window (minutes): {rate_limit_window}\n"
            f"• Max votes per user: {max_votes_per_user}\n\n"
            f"**Features:**\n"
            f"• Subscription check: {'✅ Enabled' if subscription_check == 'true' else '❌ Disabled'}\n"
            f"• Vote changes: {'✅ Allowed' if vote_change_enabled == 'true' else '❌ Not Allowed'}\n\n"
            "These settings help protect against abuse and ensure secure voting."
        )

        keyboard = [
            [InlineKeyboardButton("🔙 Back to Security", callback_data="security:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show security settings: {e}")
        await query.answer("❌ An error occurred")


async def cleanup_security_logs(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Clean up old security logs."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            # Get count before cleanup
            before_count = db.query(FailedAttempt).count()
            
            # Perform cleanup
            cleanup_expired_failed_attempts()
            
            # Get count after cleanup
            after_count = db.query(FailedAttempt).count()
            
            cleaned_count = before_count - after_count

        await query.answer(f"✅ Cleaned up {cleaned_count} old log entries")

        # Refresh the security monitor view
        await security_monitor_command(update, context)

    except Exception as e:
        logger.error(f"Error in cleanup security logs: {e}")
        await query.answer("❌ Failed to cleanup logs")
