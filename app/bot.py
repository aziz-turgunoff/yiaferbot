"""
Main bot application for the Telegram Voting Bot.

This module initializes the bot application, registers handlers,
and manages the bot lifecycle with proper startup and shutdown hooks.
"""
import logging
import asyncio
from typing import List, Any
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    ConversationHandler, filters, ContextTypes
)
from telegram.error import TelegramError

try:
    from .settings import BOT_TOKEN, LOG_LEVEL, LOG_FORMAT, LOG_FILE, LOG_HTTP_FILE, LOG_TERMINAL_OUTPUT
    from .db import init_db, close_db
    from .handlers import user_handlers, superadmin_handlers
    # Import admin handlers - simplified for now
    from .handlers.admin.post_management import admin_command, create_post_command, channel_selected, content_received, voting_set_selected, custom_buttons_received, confirm_post, cancel_creation, fix_post_message_id_command
    from .handlers.admin.statistics import stats_command
    from .handlers.admin.settings import settings_command
    from .handlers.admin.security import security_monitor_command
    from .handlers.admin.voting_control import stop_voting_command, restart_voting_command, update_counts_command
    from .handlers.admin.voting_sets import (
        voting_sets_callback_handler,
        start_voting_set_creation,
        voting_set_creation_message_handler,
        cancel_voting_set_creation,
        start_voting_set_edit,
        delete_voting_set,
        view_voting_set,
    )
    from .handlers.admin.base import (
        _reply_text, admin_cancel_callback, general_cancel_handler,
        admin_callback_handler, stats_callback_handler, settings_callback_handler,
        security_callback_handler, voting_control_callback_handler, post_management_callback_handler,
        SELECTING_CHANNEL, SENDING_CONTENT, ADDING_BUTTONS, CONFIRMING,
                    CREATING_VOTING_SET, SETTING_VOTING_SET_NAME, SETTING_VOTING_SET_BUTTONS
    )
except ImportError:
    from settings import BOT_TOKEN, LOG_LEVEL, LOG_FORMAT, LOG_FILE, LOG_HTTP_FILE, LOG_TERMINAL_OUTPUT
    from db import init_db, close_db
    from handlers import user_handlers, superadmin_handlers
    # Import admin handlers (script execution fallback)
    from handlers.admin.post_management import admin_command, create_post_command, channel_selected, content_received, voting_set_selected, custom_buttons_received, confirm_post, cancel_creation, fix_post_message_id_command
    from handlers.admin.statistics import stats_command
    from handlers.admin.settings import settings_command
    from handlers.admin.security import security_monitor_command
    from handlers.admin.voting_control import stop_voting_command, restart_voting_command, update_counts_command
    from handlers.admin.voting_sets import (
        voting_sets_callback_handler,
        start_voting_set_creation,
        voting_set_creation_message_handler,
        cancel_voting_set_creation,
        start_voting_set_edit,
        delete_voting_set,
        view_voting_set,
    )
    from handlers.admin.base import (
        _reply_text, admin_cancel_callback, general_cancel_handler,
        admin_callback_handler, stats_callback_handler, settings_callback_handler,
        security_callback_handler, voting_control_callback_handler, post_management_callback_handler,
        SELECTING_CHANNEL, SENDING_CONTENT, ADDING_BUTTONS, CONFIRMING,
        CREATING_VOTING_SET, SETTING_VOTING_SET_NAME, SETTING_VOTING_SET_BUTTONS
    )

# Configure logging
try:
    from .utils import setup_logging
    setup_logging(
        log_level=LOG_LEVEL,
        log_format=LOG_FORMAT,
        log_file=LOG_FILE,
        log_http_file=LOG_HTTP_FILE,
        terminal_output=("QUIET" if LOG_TERMINAL_OUTPUT.upper() == "QUIET" else ("INFO" if LOG_TERMINAL_OUTPUT.upper() == "NORMAL" else "DEBUG"))
    )
except ImportError:
    from utils import setup_logging
    setup_logging(
        log_level=LOG_LEVEL,
        log_format=LOG_FORMAT,
        log_file=LOG_FILE,
        log_http_file=LOG_HTTP_FILE,
        terminal_output=("QUIET" if LOG_TERMINAL_OUTPUT.upper() == "QUIET" else ("INFO" if LOG_TERMINAL_OUTPUT.upper() == "NORMAL" else "DEBUG"))
    )

logger = logging.getLogger(__name__)


class VotingBot:
    """
    Main bot application class.
    
    This class manages the bot lifecycle, handler registration,
    and provides startup/shutdown hooks for database and scheduler.
    """
    
    def __init__(self):
        """Initialize the bot application."""
        # Check if bot token is provided
        if not BOT_TOKEN:
            print("ERROR: BOT_TOKEN environment variable is required.")
            print("Please set BOT_TOKEN in your .env file.")
            print("Example: BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz")
            raise ValueError("BOT_TOKEN environment variable is required. Please set it in your .env file.")
        
        # Python 3.13 compatibility workaround
        try:
            # Try the standard builder approach first
            self.application = Application.builder().token(BOT_TOKEN).build()
        except AttributeError as e:
            if "_Updater__polling_cleanup_cb" in str(e):
                logger.warning("Python 3.13 compatibility issue detected, trying alternative initialization...")
                try:
                    # Alternative approach: create Application directly with token
                    from telegram import Bot
                    bot = Bot(BOT_TOKEN)
                    self.application = Application(bot=bot)
                    logger.info("Successfully created Application using alternative method")
                except Exception as alt_e:
                    logger.error(f"Alternative initialization also failed: {alt_e}")
                    logger.error("This is a known issue with python-telegram-bot and Python 3.13")
                    logger.error("Please use Python 3.11 or 3.12 for optimal compatibility")
                    raise RuntimeError(
                        "Python 3.13 compatibility issue with python-telegram-bot. "
                        "Please use Python 3.11 or 3.12, or wait for a library update."
                    ) from e
            else:
                raise
        self._setup_error_handler()
        self._register_handlers()
    
    def _setup_error_handler(self):
        """Set up global error handler for all updates."""
        async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            """Handle errors in bot updates."""
            logger.error(f"Exception while handling an update: {context.error}")
            
            # Log the error details
            if update:
                logger.error(f"Update {update} caused error {context.error}")
                if update.callback_query:
                    logger.error(f"Callback query data: {update.callback_query.data}")
                elif update.message:
                    logger.error(f"Message text: {update.message.text}")
            
            # Try to send error message to user
            try:
                if update and update.effective_chat:
                    await context.bot.send_message(
                        chat_id=update.effective_chat.id,
                        text="❌ An error occurred while processing your request. Please try again later."
                    )
            except Exception as e:
                logger.error(f"Failed to send error message to user: {e}")
        
        self.application.add_error_handler(error_handler)
    
    def _register_handlers(self):
        """Register all bot handlers."""
        logger.info("Registering bot handlers...")
        
        # Register user handlers
        self._register_user_handlers()
        
        # Register admin handlers
        self._register_admin_handlers()
        
        # Register superadmin handlers
        self._register_superadmin_handlers()
        
        # Register test commands
        self.application.add_handler(CommandHandler("test", self._test_command))
        self.application.add_handler(CommandHandler("test_admin", self._test_admin_command))
        
        logger.info("All handlers registered successfully")
    
    def _register_user_handlers(self):
        """Register user handlers."""
        logger.info("Registering user handlers...")
        
        # Register vote handlers
        user_handlers.register_vote_handlers(self.application)
        
        logger.info("User handlers registered successfully")
    
    def _register_admin_handlers(self):
        """Register admin handlers."""
        logger.info("Registering admin handlers...")
        
        # Command handlers
        self.application.add_handler(
            CommandHandler("admin", admin_command)
        )
        self.application.add_handler(
            CommandHandler("create_post", create_post_command)
        )
        self.application.add_handler(
            CommandHandler("stats", stats_command)
        )
        self.application.add_handler(
            CommandHandler("settings", settings_command)
        )
        self.application.add_handler(
            CommandHandler("stop_voting", stop_voting_command)
        )
        self.application.add_handler(
            CommandHandler("restart_voting", restart_voting_command)
        )
        self.application.add_handler(
            CommandHandler("update_counts", update_counts_command)
        )
        self.application.add_handler(
            CommandHandler("security", security_monitor_command)
        )
        self.application.add_handler(
            CommandHandler("fix_post_id", fix_post_message_id_command)
        )
        # Removed legacy add_voting registration here; now registered below if available
        # Add voting command will be registered below if available

        # Post creation conversation handler
        post_creation_handler = ConversationHandler(
            entry_points=[
                CommandHandler("create_post", create_post_command),
                CallbackQueryHandler(create_post_command, pattern="^admin:create_post$")
            ],
            states={
                SELECTING_CHANNEL: [
                    CallbackQueryHandler(channel_selected, pattern="^channel:"),
                    CallbackQueryHandler(admin_cancel_callback, pattern="^admin:cancel$")
                ],
                SENDING_CONTENT: [
                    MessageHandler(filters.TEXT | filters.PHOTO | filters.VIDEO | filters.Document.ALL, content_received),
                    CommandHandler("cancel", cancel_creation)
                ],
                ADDING_BUTTONS: [
                    CallbackQueryHandler(voting_set_selected, pattern="^voting_set:"),
                    MessageHandler(filters.TEXT & ~filters.COMMAND, custom_buttons_received),
                    CallbackQueryHandler(admin_cancel_callback, pattern="^admin:cancel$")
                ],
                CONFIRMING: [
                    CallbackQueryHandler(confirm_post, pattern="^confirm:"),
                    CallbackQueryHandler(admin_cancel_callback, pattern="^admin:cancel$")
                ]
            },
            fallbacks=[
                CommandHandler("cancel", cancel_creation),
                CallbackQueryHandler(admin_cancel_callback, pattern="^admin:cancel$")
            ],
            per_message=False,
            per_chat=True,
            per_user=True
        )
        
        self.application.add_handler(post_creation_handler)

        # Add Voting flow (button-driven)
        try:
            from .handlers.admin.post_management import start_add_voting, receive_forward_for_add_voting, select_voting_set_callback as pm_select_voting_set_callback, confirm_add_voting_callback, AddVotingStates as PMAddVotingStates
        except ImportError:
            from handlers.admin.post_management import start_add_voting, receive_forward_for_add_voting, select_voting_set_callback as pm_select_voting_set_callback, confirm_add_voting_callback, AddVotingStates as PMAddVotingStates

        add_voting_flow = ConversationHandler(
            entry_points=[
                CallbackQueryHandler(start_add_voting, pattern="^admin:add_voting$")
            ],
            states={
                PMAddVotingStates.waiting_forward: [
                    MessageHandler(filters.ALL & ~filters.COMMAND, receive_forward_for_add_voting)
                ],
                PMAddVotingStates.selecting_voting_set: [
                    CallbackQueryHandler(pm_select_voting_set_callback, pattern="^select_voting_set:")
                ],
                PMAddVotingStates.confirming: [
                    CallbackQueryHandler(confirm_add_voting_callback, pattern="^confirm_add_voting:")
                ]
            },
            fallbacks=[
                CallbackQueryHandler(admin_cancel_callback, pattern="^admin:cancel$"),
                CommandHandler("cancel", admin_cancel_callback)
            ],
            per_message=False,
            per_chat=True,
            per_user=True
        )
        self.application.add_handler(add_voting_flow)

        # Voting set creation conversation handler
        voting_set_creation_handler = ConversationHandler(
            entry_points=[
                CallbackQueryHandler(start_voting_set_creation, pattern="^voting_sets:create$"),
                # Allow editing flow to enter the same conversation states
                CallbackQueryHandler(start_voting_set_edit, pattern="^voting_sets:edit:\\d+$")
            ],
            states={
                SETTING_VOTING_SET_NAME: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, voting_set_creation_message_handler),
                    CallbackQueryHandler(cancel_voting_set_creation, pattern="^voting_sets:back$")
                ],

                SETTING_VOTING_SET_BUTTONS: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, voting_set_creation_message_handler),
                    CallbackQueryHandler(cancel_voting_set_creation, pattern="^voting_sets:back$")
                ]
            },
            fallbacks=[
                CommandHandler("cancel", cancel_voting_set_creation),
                CallbackQueryHandler(cancel_voting_set_creation, pattern="^voting_sets:back$")
            ],
            per_message=False,
            per_chat=True,
            per_user=True
        )
        
        self.application.add_handler(voting_set_creation_handler)

        # Remove old /add_voting conversation; now handled by admin button flow above

        # Callback query handlers for admin panel buttons
        self.application.add_handler(
            CallbackQueryHandler(
                admin_callback_handler,
                pattern="^admin:"
            )
        )

        # /add_voting command no longer required; replaced with button-driven flow
        
        # Callback query handlers for voting sets
        self.application.add_handler(
            CallbackQueryHandler(
                voting_sets_callback_handler,
                pattern="^voting_sets:"
            )
        )
        
        # Callback query handlers for statistics
        self.application.add_handler(
            CallbackQueryHandler(
                stats_callback_handler,
                pattern="^stats:"
            )
        )
        
        # Callback query handlers for settings
        self.application.add_handler(
            CallbackQueryHandler(
                settings_callback_handler,
                pattern="^settings:"
            )
        )
        
        # Callback query handlers for security
        self.application.add_handler(
            CallbackQueryHandler(
                security_callback_handler,
                pattern="^security:"
            )
        )
        
        # Callback query handlers for voting control
        self.application.add_handler(
            CallbackQueryHandler(
                voting_control_callback_handler,
                pattern="^(stop_voting:|stop_vote:|restart_voting:|restart_vote:|update_counts:)"
            )
        )
        
        # Callback query handlers for post management
        self.application.add_handler(
            CallbackQueryHandler(
                post_management_callback_handler,
                pattern="^(channel:|post:|manage_posts:|send_now:)"
            )
        )
        
        logger.info("Admin handlers registered successfully")
    
    def _register_superadmin_handlers(self):
        """Register superadmin handlers."""
        logger.info("Registering superadmin handlers...")
        
        # Command handlers
        self.application.add_handler(
            CommandHandler("superadmin", superadmin_handlers.superadmin_command)
        )
        self.application.add_handler(
            CommandHandler("add_channel", superadmin_handlers.add_channel_command)
        )
        self.application.add_handler(
            CommandHandler("list_channels", superadmin_handlers.list_channels_command)
        )
        
        # Callback query handlers
        self.application.add_handler(
            CallbackQueryHandler(
                superadmin_handlers.superadmin_callback_handler,
                pattern="^superadmin:(?!add_channel$)"
            )
        )
        self.application.add_handler(
            CallbackQueryHandler(
                superadmin_handlers.manage_channel,
                pattern="^channel_manage:"
            )
        )
        self.application.add_handler(
            CallbackQueryHandler(
                superadmin_handlers.toggle_channel_setting,
                pattern="^channel_toggle_(status|post|sub):"
            )
        )
        self.application.add_handler(
            CallbackQueryHandler(
                superadmin_handlers.delete_channel,
                pattern="^channel_delete:"
            )
        )
        
        # Conversation handler for adding channels
        logger.info("Registering superadmin add channel conversation handler...")
        self.application.add_handler(
            ConversationHandler(
                entry_points=[
                    CommandHandler("add_channel", superadmin_handlers.add_channel_command),
                    CallbackQueryHandler(superadmin_handlers.add_channel_command, pattern="^superadmin:add_channel$")
                ],
                states={
                    superadmin_handlers.ENTERING_CHANNEL: [
                        CallbackQueryHandler(
                            superadmin_handlers.add_channel_command,
                            pattern="^superadmin:back_step$"
                        ),
                        MessageHandler(
                            filters.TEXT & ~filters.COMMAND,
                            superadmin_handlers.channel_received
                        ),
                        CommandHandler("cancel", superadmin_handlers.cancel_add_channel)
                    ],
                    superadmin_handlers.CONFIRMING_CHANNEL: [
                        CallbackQueryHandler(
                            superadmin_handlers.channel_confirmed,
                            pattern="^(confirm|cancel)$"
                        )
                    ],
                    superadmin_handlers.SELECTING_PURPOSE: [
                        CallbackQueryHandler(
                            superadmin_handlers.purpose_selected,
                            pattern="^purpose:(post_only|sub_only|both)$"
                        ),
                        CallbackQueryHandler(
                            superadmin_handlers.purpose_selected,
                            pattern="^cancel$"
                        )
                    ]
                },
                fallbacks=[
                    CommandHandler("cancel", superadmin_handlers.cancel_add_channel),
                    CallbackQueryHandler(general_cancel_handler, pattern="^admin:cancel$")
                ],
                per_message=False,
                per_chat=True,
                per_user=True
            )
        )
        logger.info("Superadmin add channel conversation handler registered successfully")

        # Broadcast conversation handler
        logger.info("Registering superadmin broadcast conversation handler...")
        self.application.add_handler(
            ConversationHandler(
                entry_points=[
                    CallbackQueryHandler(superadmin_handlers.start_broadcast_command, pattern="^superadmin:broadcast$")
                ],
                states={
                    superadmin_handlers.BROADCAST_WAITING_MESSAGE: [
                        MessageHandler(filters.ALL & ~filters.COMMAND, superadmin_handlers.receive_broadcast_message)
                    ],
                    superadmin_handlers.BROADCAST_CONFIRMING: [
                        CallbackQueryHandler(superadmin_handlers.broadcast_callback, pattern="^broadcast:(confirm|cancel|target|add_buttons)$")
                    ],
                    superadmin_handlers.BROADCAST_WAITING_BUTTONS: [
                        MessageHandler(filters.TEXT & ~filters.COMMAND, superadmin_handlers.receive_broadcast_buttons)
                    ]
                },
                fallbacks=[
                    CommandHandler("cancel", superadmin_handlers.cancel_add_channel)
                ],
                per_message=False,
                per_chat=True,
                per_user=True
            )
        )
        logger.info("Superadmin broadcast conversation handler registered successfully")
    
    
    
    async def _init_database(self) -> None:
        """Initialize database connection and tables."""
        logger.info("Initializing database...")
        init_db()
        logger.info("Database initialized successfully")
    
    async def _close_database(self) -> None:
        """Close database connections."""
        logger.info("Closing database connections...")
        close_db()
        logger.info("Database connections closed")
    
    async def _test_connection(self) -> bool:
        """Test connection to Telegram servers."""
        try:
            logger.info("Testing connection to Telegram servers...")
            
            # Test basic connectivity
            import socket
            try:
                socket.create_connection(("api.telegram.org", 443), timeout=10)
                logger.info("Basic connectivity to Telegram servers: OK")
            except Exception as e:
                logger.error(f"Basic connectivity test failed: {e}")
                return False
            
            # Test bot token
            try:
                await asyncio.wait_for(self.application.bot.get_me(), timeout=15.0)
                bot_info = await self.application.bot.get_me()
                logger.info(f"Bot token test: OK - @{bot_info.username} (ID: {bot_info.id})")
                return True
            except Exception as e:
                logger.error(f"Bot token test failed: {e}")
                return False
                
        except Exception as e:
            logger.error(f"Connection test failed: {e}")
            return False
    
    async def _test_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Simple test command to verify the bot is working."""
        try:
            await update.message.reply_text(
                "✅ **Bot Test Command**\n\n"
                "The bot is working correctly!\n"
                "You can now use:\n"
                "• /admin - Admin panel\n"
                "• /superadmin - Superadmin panel\n"
                "• /help - Help information",
                parse_mode='Markdown'
            )
        except Exception as e:
            logger.error(f"Error in test command: {e}")
            await update.message.reply_text("❌ Error in test command")
    
    async def _test_admin_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Test admin functionality directly."""
        try:
            user = update.effective_user
            logger.info(f"Test admin command called by user {user.id}")
            
            # Check if user is admin
            from handlers.admin.post_management import is_admin
            is_admin_status = is_admin(user.id)
            logger.info(f"User {user.id} admin status: {is_admin_status}")
            
            # Try to get channels
            from handlers.admin.base import get_db_session
            from models import Channel
            
            with get_db_session() as db:
                try:
                    # Try new filter first
                    channels = db.query(Channel).filter(
                        Channel.is_active == True,
                        Channel.for_post_creation == True
                    ).all()
                    logger.info(f"Found {len(channels)} channels with new filter")
                except Exception as e:
                    logger.warning(f"New filter failed: {e}, trying fallback")
                    channels = db.query(Channel).filter(Channel.is_active == True).all()
                    logger.info(f"Fallback: Found {len(channels)} active channels")
                
                channel_info = []
                for channel in channels:
                    try:
                        channel_info.append({
                            'id': channel.id,
                            'title': channel.title,
                            'active': channel.is_active,
                            'post_creation': getattr(channel, 'for_post_creation', 'N/A'),
                            'subscription': getattr(channel, 'for_subscription', 'N/A')
                        })
                    except Exception as e:
                        logger.error(f"Error processing channel {channel.id}: {e}")
                        channel_info.append({'id': channel.id, 'error': str(e)})
            
            await update.message.reply_text(
                f"🔍 **Admin Test Results**\n\n"
                f"**User ID:** {user.id}\n"
                f"**Admin Status:** {is_admin_status}\n"
                f"**Channels Found:** {len(channels)}\n\n"
                f"**Channel Details:**\n" + 
                "\n".join([f"• {c.get('title', f'ID:{c.get('id')}')} - Active: {c.get('active')} - Post: {c.get('post_creation')} - Sub: {c.get('subscription')}" for c in channel_info]),
                parse_mode='Markdown'
            )
            
        except Exception as e:
            logger.error(f"Error in test admin command: {e}", exc_info=True)
            await update.message.reply_text(f"❌ Error in test admin command: {str(e)}")
    
    def main(self) -> None:
        """Main entry point for the bot."""
        try:
            # Python 3.13 event loop compatibility fix
            if hasattr(asyncio, 'WindowsProactorEventLoopPolicy'):
                asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
            
            # Try to run with proper event loop handling
            try:
                asyncio.run(self._run_bot())
            except RuntimeError as e:
                if "event loop is already running" in str(e):
                    # Alternative approach for Python 3.13
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    try:
                        loop.run_until_complete(self._run_bot())
                    finally:
                        loop.close()
                else:
                    raise
            except Exception as e:
                if "Timed out" in str(e) or "ConnectTimeout" in str(e):
                    logger.error("Connection to Telegram servers timed out. Please check:")
                    logger.error("1. Your internet connection")
                    logger.error("2. Your BOT_TOKEN is correct")
                    logger.error("3. Your firewall settings")
                    logger.error("4. Telegram servers status")
                else:
                    logger.error(f"Unexpected error: {e}")
                raise
                
        except KeyboardInterrupt:
            logger.info("Bot stopped by user")
        except Exception as e:
            logger.error(f"Fatal error: {e}")
            raise
    
    async def _run_bot(self) -> None:
        """Run the bot with proper startup and shutdown hooks."""
        try:
            # Initialize database
            await self._init_database()
            
            # Test connection before starting
            connection_ok = await self._test_connection()
            if not connection_ok:
                logger.error("Connection test failed. Bot will not start.")
                return
            
            logger.info("Starting bot polling...")
            
            # Start the bot
            await self.application.initialize()
            await self.application.start()
            await self.application.updater.start_polling()
            
            logger.info("Bot started successfully!")
            
            # Keep the bot running
            # In newer versions, we need to keep the event loop running
            while True:
                await asyncio.sleep(1)
            
        except Exception as e:
            logger.error(f"Error running bot: {e}")
            raise
        finally:
            # Ensure proper shutdown
            try:
                await self.application.stop()
                await self.application.shutdown()
                await self._close_database()
            except Exception as e:
                logger.error(f"Error during shutdown: {e}")


def main():
    """Main entry point."""
    try:
        bot = VotingBot()
        bot.main()
    except Exception as e:
        print(f"Fatal error: {e}")
        exit(1)


if __name__ == "__main__":
    main()


