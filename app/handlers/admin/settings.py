"""
Settings and configuration handlers for admin functions.
"""

import logging
from typing import Optional
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from .base import (
    _reply_text, get_db_session, is_admin, require_role
)

# Import models from the main models module
try:
    from ...models import Settings
except ImportError:
    from models import Settings

logger = logging.getLogger(__name__)


def escape_markdown(text: str) -> str:
    """
    Escape special characters in text to prevent Markdown parsing errors.
    
    Args:
        text: Text to escape
        
    Returns:
        str: Escaped text safe for Markdown
    """
    if not text:
        return text
    
    # Escape all Markdown special characters
    special_chars = ['*', '_', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    escaped_text = text
    for char in special_chars:
        escaped_text = escaped_text.replace(char, f'\\{char}')
    
    return escaped_text


@require_role("admin")
async def settings_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the /settings command."""
    try:
        user = update.effective_user
        if not is_admin(user.id):
            await _reply_text(update, context, "❌ You don't have admin permissions.")
            return

        # Get current settings
        with get_db_session() as db:
            settings = db.query(Settings).filter(Settings.channel_id.is_(None)).first()
            if not settings:
                # Create default settings
                settings = Settings(
                    channel_id=None,
                    parse_mode="HTML",
                    disable_web_page_preview=False,
                    disable_notification=False,
                    default_voting_allowed=True,
                    default_allow_vote_changes=False,
                    default_voting_buttons='["Yes", "No"]',
                    created_by=user.id
                )
                db.add(settings)
                db.commit()

        text = (
            "⚙️ **Bot Settings**\n\n"
            f"**General Settings:**\n"
            f"• Default Parse Mode: {settings.parse_mode or 'HTML'}\n"
            f"• Default Web Preview: {'✅ Enabled' if not settings.disable_web_page_preview else '❌ Disabled'}\n"
            f"• Default Notifications: {'✅ Enabled' if not settings.disable_notification else '❌ Disabled'}\n\n"
            f"**Voting Settings:**\n"
            f"• Default Vote Changes: {'✅ Allowed' if settings.default_allow_vote_changes else '❌ Not Allowed'}\n"
            f"• Default Voting: {'✅ Enabled' if settings.default_voting_allowed else '❌ Disabled'}\n\n"
            "Select an option to modify settings:"
        )

        keyboard = [
            [InlineKeyboardButton("📝 General Settings", callback_data="settings:general")],
            [InlineKeyboardButton("🗳️ Voting Settings", callback_data="settings:voting")],
            [InlineKeyboardButton("🔧 Advanced Settings", callback_data="settings:advanced")],
            [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]
        ]

        await _reply_text(
            update, context, text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in settings command: {e}")
        await _reply_text(update, context, "❌ An error occurred. Please try again.")


async def settings_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle settings callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data == "settings:general":
            await show_general_settings(update, context)
        elif data == "settings:voting":
            await show_voting_settings(update, context)
        elif data == "settings:advanced":
            await show_advanced_settings(update, context)
        elif data.startswith("settings:toggle:"):
            await toggle_setting(update, context, data.split(":")[2])
        elif data.startswith("settings:set:"):
            await set_setting(update, context, data.split(":")[2])
        elif data.startswith("settings:set_parse:"):
            await set_parse_mode(update, context, data.split(":")[2])
        elif data == "settings:back":
            await settings_command(update, context)
        elif data == "settings:db_info":
            await show_database_info(update, context)
        elif data == "settings:system_info":
            await show_system_info(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in settings callback handler: {e}")
        await query.answer("❌ An error occurred")


async def show_general_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show general settings options."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            settings = db.query(Settings).filter(Settings.channel_id.is_(None)).first()

        text = (
            "📝 **General Settings**\n\n"
            "Configure default behavior for new posts:\n\n"
            f"**Parse Mode:** {settings.parse_mode or 'HTML'}\n"
            f"**Web Preview:** {'✅ Enabled' if not settings.disable_web_page_preview else '❌ Disabled'}\n"
            f"**Notifications:** {'✅ Enabled' if not settings.disable_notification else '❌ Disabled'}\n\n"
            "Select an option to modify:"
        )

        keyboard = [
            [InlineKeyboardButton("📝 Parse Mode", callback_data="settings:set:parse_mode")],
            [InlineKeyboardButton("🌐 Web Preview", callback_data="settings:toggle:web_preview")],
            [InlineKeyboardButton("🔔 Notifications", callback_data="settings:toggle:notifications")],
            [InlineKeyboardButton("🔙 Back to Settings", callback_data="settings:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show general settings: {e}")
        await query.answer("❌ An error occurred")


async def show_voting_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show voting settings options."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            settings = db.query(Settings).filter(Settings.channel_id.is_(None)).first()

        text = (
            "🗳️ **Voting Settings**\n\n"
            "Configure default voting behavior:\n\n"
            f"**Voting Enabled:** {'✅ Yes' if settings.default_voting_allowed else '❌ No'}\n"
            f"**Vote Changes:** {'✅ Allowed' if settings.default_allow_vote_changes else '❌ Not Allowed'}\n\n"
            "Select an option to modify:"
        )

        keyboard = [
            [InlineKeyboardButton("🗳️ Enable Voting", callback_data="settings:toggle:voting_enabled")],
            [InlineKeyboardButton("🔄 Vote Changes", callback_data="settings:toggle:vote_changes")],
            [InlineKeyboardButton("🔙 Back to Settings", callback_data="settings:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show voting settings: {e}")
        await query.answer("❌ An error occurred")


async def show_advanced_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show advanced settings options."""
    try:
        query = update.callback_query

        text = (
            "🔧 **Advanced Settings**\n\n"
            "Advanced configuration options:\n\n"
            "• **Database Management**\n"
            "• **Logging Configuration**\n"
            "• **Security Settings**\n"
            "• **Performance Tuning**\n\n"
            "These settings are typically configured via environment variables or database directly."
        )

        keyboard = [
            [InlineKeyboardButton("🗄️ Database Info", callback_data="settings:db_info")],
            [InlineKeyboardButton("📋 System Info", callback_data="settings:system_info")],
            [InlineKeyboardButton("🔙 Back to Settings", callback_data="settings:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show advanced settings: {e}")
        await query.answer("❌ An error occurred")


async def toggle_setting(update: Update, context: ContextTypes.DEFAULT_TYPE, setting_name: str) -> None:
    """Toggle a boolean setting."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            settings = db.query(Settings).filter(Settings.channel_id.is_(None)).first()
            if not settings:
                settings = Settings(
                    channel_id=None,
                    parse_mode="HTML",
                    disable_web_page_preview=False,
                    disable_notification=False,
                    default_voting_allowed=True,
                    default_allow_vote_changes=False,
                    default_voting_buttons='["Yes", "No"]',
                    created_by=query.from_user.id
                )
                db.add(settings)

            # Toggle the appropriate setting
            if setting_name == "web_preview":
                settings.disable_web_page_preview = not settings.disable_web_page_preview
                setting_display = "Web Preview"
                new_value = "✅ Enabled" if not settings.disable_web_page_preview else "❌ Disabled"
            elif setting_name == "notifications":
                settings.disable_notification = not settings.disable_notification
                setting_display = "Notifications"
                new_value = "✅ Enabled" if not settings.disable_notification else "❌ Disabled"
            elif setting_name == "voting_enabled":
                settings.default_voting_allowed = not settings.default_voting_allowed
                setting_display = "Voting"
                new_value = "✅ Enabled" if settings.default_voting_allowed else "❌ Disabled"
            elif setting_name == "vote_changes":
                settings.default_allow_vote_changes = not settings.default_allow_vote_changes
                setting_display = "Vote Changes"
                new_value = "✅ Allowed" if settings.default_allow_vote_changes else "❌ Not Allowed"
            else:
                await query.answer("❌ Invalid setting")
                return

            db.commit()

        await query.answer(f"✅ {setting_display} set to {new_value}")

        # Refresh the appropriate settings view
        if setting_name in ["web_preview", "notifications"]:
            await show_general_settings(update, context)
        elif setting_name in ["voting_enabled", "vote_changes"]:
            await show_voting_settings(update, context)

    except Exception as e:
        logger.error(f"Error in toggle setting: {e}")
        await query.answer("❌ Failed to update setting")


async def set_setting(update: Update, context: ContextTypes.DEFAULT_TYPE, setting_name: str) -> None:
    """Set a specific setting value."""
    try:
        query = update.callback_query

        if setting_name == "parse_mode":
            # Show parse mode options
            text = (
                "📝 **Parse Mode Selection**\n\n"
                "Choose the default parse mode for new posts:\n\n"
                "• **HTML** - HTML formatting\n"
                "• **Markdown** - Markdown formatting\n"
                "• **None** - Plain text\n\n"
                "Select an option:"
            )

            keyboard = [
                [InlineKeyboardButton("HTML", callback_data="settings:set_parse:HTML")],
                [InlineKeyboardButton("Markdown", callback_data="settings:set_parse:Markdown")],
                [InlineKeyboardButton("None", callback_data="settings:set_parse:None")],
                [InlineKeyboardButton("🔙 Back", callback_data="settings:general")]
            ]

            await query.edit_message_text(
                text,
                parse_mode='Markdown',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        else:
            await query.answer("❌ Invalid setting")

    except Exception as e:
        logger.error(f"Error in set setting: {e}")
        await query.answer("❌ An error occurred")


async def set_parse_mode(update: Update, context: ContextTypes.DEFAULT_TYPE, parse_mode: str) -> None:
    """Set the parse mode setting."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            settings = db.query(Settings).filter(Settings.channel_id.is_(None)).first()
            if not settings:
                settings = Settings(
                    channel_id=None,
                    parse_mode="HTML",
                    disable_web_page_preview=False,
                    disable_notification=False,
                    default_voting_allowed=True,
                    default_allow_vote_changes=False,
                    default_voting_buttons='["Yes", "No"]',
                    created_by=query.from_user.id
                )
                db.add(settings)

            settings.parse_mode = parse_mode if parse_mode != "None" else None
            db.commit()

        await query.answer(f"✅ Parse mode set to {parse_mode}")
        await show_general_settings(update, context)

    except Exception as e:
        logger.error(f"Error in set parse mode: {e}")
        await query.answer("❌ Failed to update parse mode")


async def show_database_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show database information."""
    try:
        query = update.callback_query

        try:
            from ...db import get_database_info
        except ImportError:
            from db import get_database_info
        
        db_info = get_database_info()
        
        text = (
            "🗄️ **Database Information**\n\n"
            f"**Status:** {'✅ Healthy' if db_info.get('healthy', False) else '❌ Unhealthy'}\n"
            f"**Tables:** {len(db_info.get('tables', []))}\n\n"
        )
        
        if 'counts' in db_info:
            text += "**Record Counts:**\n"
            for table, count in db_info['counts'].items():
                # Escape special characters in table names to prevent Markdown parsing errors
                safe_table = escape_markdown(table)
                text += f"• {safe_table}: {count}\n"
        
        if 'error' in db_info:
            # Escape special characters in error messages
            safe_error = escape_markdown(db_info['error'])
            text += f"\n**Error:** {safe_error}"

        keyboard = [
            [InlineKeyboardButton("🔙 Back to Advanced", callback_data="settings:advanced")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show database info: {e}")
        await query.answer("❌ An error occurred")


async def show_system_info(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show system information."""
    try:
        query = update.callback_query

        import platform
        
        # Get basic system information
        system_info = {
            'platform': platform.system(),
            'platform_version': platform.version(),
            'python_version': platform.python_version(),
        }
        
        # Escape special characters in system info to prevent Markdown parsing errors
        safe_platform = escape_markdown(system_info['platform'])
        safe_version = escape_markdown(system_info['platform_version'])
        safe_python = escape_markdown(system_info['python_version'])
        
        text = (
            "📋 **System Information**\n\n"
            f"**Platform:** {safe_platform} {safe_version}\n"
            f"**Python:** {safe_python}\n"
        )
        
        # Try to get additional system info if psutil is available
        try:
            import psutil
            system_info.update({
                'cpu_count': psutil.cpu_count(),
                'memory_total': f"{psutil.virtual_memory().total / (1024**3):.1f} GB",
                'memory_available': f"{psutil.virtual_memory().available / (1024**3):.1f} GB",
                'disk_usage': f"{psutil.disk_usage('/').percent:.1f}%"
            })
            
            text += (
                f"**CPU Cores:** {system_info['cpu_count']}\n"
                f"**Memory:** {escape_markdown(system_info['memory_available'])} / {escape_markdown(system_info['memory_total'])} available\n"
                f"**Disk Usage:** {escape_markdown(system_info['disk_usage'])}\n"
            )
        except ImportError:
            text += "**Note:** Install psutil for detailed system information\n"
        except Exception as e:
            text += f"**Note:** Could not retrieve detailed system info: {str(e)}\n"

        keyboard = [
            [InlineKeyboardButton("🔙 Back to Advanced", callback_data="settings:advanced")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show system info: {e}")
        await query.answer("❌ An error occurred")
