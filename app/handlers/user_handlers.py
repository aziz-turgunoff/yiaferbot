"""
Unified Voting Handlers - Fully Functional Deep Link Voting System
Enhanced version with complete voting flow, security features, and user experience improvements
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, Tuple
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler, filters
from telegram.error import TelegramError

try:
    from models import User, Post, VoteButton, Vote, PendingVote, Channel, FailedAttempt
    from utils import (
        is_admin, is_superadmin, gen_6_digit_code, make_callback_key,
        check_subscriptions, check_rate_limit, record_failed_attempt,
        create_pending_vote, cleanup_expired_pending_votes,
        get_channel_settings, check_vote_permissions, update_vote_counts
    )
    from db import get_db_session
    from services.keyboards_factory import get_keyboard_factory
except ImportError:
    # For relative imports, if package structure is different
    from ..models import User, Post, VoteButton, Vote, PendingVote, Channel, FailedAttempt
    from ..utils import (
        is_admin, is_superadmin, gen_6_digit_code, make_callback_key,
        check_subscriptions, check_rate_limit, record_failed_attempt,
        create_pending_vote, cleanup_expired_pending_votes,
        get_channel_settings, check_vote_permissions, update_vote_counts
    )
    from ..db import get_db_session
    from ..services.keyboards_factory import get_keyboard_factory

logger = logging.getLogger(__name__)

# Conversation states
WAITING_FOR_CODE = 1
WAITING_FOR_SUBSCRIPTION = 2


class VoteFlowManager:
    """Manages the complete voting flow from deep link to vote recording."""

    @staticmethod
    async def handle_channel_vote_click(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """User clicks vote button in channel → handle vote directly"""
        try:
            query = update.callback_query
            user = update.effective_user
            if not user:
                await query.answer("❌ Foydalanuvchi topilmadi")
                return

            data = query.data
            if not data.startswith("direct_vote:"):
                await query.answer("❌ Noto‘g‘ri tugma ma’lumoti")
                return

            try:
                _, post_id, button_id = data.split(":")
                post_id = int(post_id)
                button_id = int(button_id)
            except (ValueError, IndexError):
                await query.answer("❌ Tugma ma’lumotlari formati noto‘g‘ri")
                return

            logger.info(f"Channel vote click: user {user.id}, post {post_id}, button {button_id}")

            # Ensure user exists in database
            await VoteFlowManager._ensure_user_exists(user)

            # Validate the vote request
            validation_result = await VoteFlowManager._validate_vote_request(user.id, post_id, button_id)
            if not validation_result['valid']:
                await query.answer(f"❌ {validation_result['message']}")
                return

            # Store vote context for the conversation
            context.user_data['vote_context'] = {
                'post_id': post_id,
                'button_id': button_id,
                'started_at': datetime.now(timezone.utc)
            }

            # Show subscription check directly
            await VoteFlowManager.show_subscription_check(update, context, post_id, button_id)

        except Exception as e:
            logger.error(f"Error handling channel vote click: {e}")
            await query.answer("❌ Xatolik yuz berdi. Iltimos, keyinroq urinib ko‘ring.")

    @staticmethod
    async def start_with_deep_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Enhanced start command that handles deep link voting with comprehensive validation"""
        try:
            user = update.effective_user
            if not user:
                logger.error("No effective user in update")
                return ConversationHandler.END

            # Parse deep link payload
            payload = await VoteFlowManager._parse_deep_link_payload(update, context)
            logger.info(f"/start received. User: {user.id}, Payload: {payload}")

            # Ensure user exists in database
            await VoteFlowManager._ensure_user_exists(user)

            # Handle both legacy and vote-style payloads
            if payload and payload.startswith("vote_"):
                try:
                    logger.info(f"[DEBUG] Processing vote-style payload: {payload}")
                    # vote_{button_id}_p_{message_id}
                    parts = payload.split("_")
                    button_id = int(parts[1])
                    logger.info(f"[DEBUG] Parsed button_id: {button_id}")
                    
                    # Resolve post_id from button
                    with get_db_session() as db:
                        button = db.query(VoteButton).filter(VoteButton.id == button_id).first()
                        if not button:
                            logger.error(f"[ERROR] Button not found: {button_id}")
                            await VoteFlowManager._reply_text(update, context, "❌ Noto‘g‘ri ovoz berish havolasi.")
                            return ConversationHandler.END
                        post_id = button.post_id
                        logger.info(f"[DEBUG] Resolved post_id: {post_id} from button: {button_id}")
                    
                    # Validate and proceed
                    logger.info(f"[DEBUG] Validating vote request: user_id={user.id}, post_id={post_id}, button_id={button_id}")
                    validation_result = await VoteFlowManager._validate_vote_request(user.id, post_id, button_id)
                    if not validation_result['valid']:
                        logger.error(f"[ERROR] Vote validation failed: {validation_result['message']}")
                        await update.message.reply_text(f"❌ {validation_result['message']}")
                        return ConversationHandler.END
                    
                    logger.info(f"[SUCCESS] Vote validation successful, storing context")
                    context.user_data['vote_context'] = {
                        'post_id': post_id,
                        'button_id': button_id,
                        'started_at': datetime.now(timezone.utc)
                    }
                    
                    logger.info(f"[DEBUG] Showing subscription check for post_id={post_id}, button_id={button_id}")
                    return await VoteFlowManager.show_subscription_check(update, context, post_id, button_id)
                    
                except Exception as e:
                    logger.error(f"[ERROR] Error processing vote-style payload '{payload}': {e}", exc_info=True)
                    await update.message.reply_text("❌ Ovoz berish havolasi formati noto‘g‘ri.")
                    return ConversationHandler.END

            elif payload and ":" in payload:
                try:
                    # Handle standard format: post_id:button_id
                    post_id, button_id = payload.split(":")
                    
                    post_id = int(post_id)
                    button_id = int(button_id)
                    logger.info(f"Deep link detected: post_id={post_id}, button_id={button_id}")

                    # Validate the vote request
                    validation_result = await VoteFlowManager._validate_vote_request(user.id, post_id, button_id)
                    if not validation_result['valid']:
                        await update.message.reply_text(f"❌ {validation_result['message']}")
                        return ConversationHandler.END

                    # Store vote context for the conversation
                    context.user_data['vote_context'] = {
                        'post_id': post_id,
                        'button_id': button_id,
                        'started_at': datetime.now(timezone.utc)
                    }

                    # Show subscription check
                    return await VoteFlowManager.show_subscription_check(update, context, post_id, button_id)

                except (ValueError, IndexError) as e:
                    logger.warning(f"Invalid deep link payload: {payload}, error: {e}")
                    await update.message.reply_text("❌ Ovoz berish havolasi formati noto‘g‘ri.")
                    return ConversationHandler.END

            # Default welcome message
            await VoteFlowManager._show_welcome_message(update)
            return ConversationHandler.END

        except Exception as e:
            logger.error(f"Error in start command: {e}")
            await update.message.reply_text("⚠️ Xatolik yuz berdi. Iltimos, keyinroq urinib ko‘ring.")
            return ConversationHandler.END

    @staticmethod
    async def show_subscription_check(update: Update, context: ContextTypes.DEFAULT_TYPE,
                                      post_id: int, button_id: int) -> int:
        """Show subscription check UI with enhanced user experience"""
        try:
            logger.info(f"[DEBUG] show_subscription_check called with post_id={post_id}, button_id={button_id}")
            
            # Get post and channel information
            logger.info(f"[DEBUG] Getting post info for post_id={post_id}, button_id={button_id}")
            post_info = await VoteFlowManager._get_post_info(post_id, button_id)
            if not post_info['valid']:
                logger.error(f"[ERROR] Post info validation failed: {post_info['message']}")
                await VoteFlowManager._reply_text(update, context, f"❌ {post_info['message']}")
                return ConversationHandler.END

            post = post_info['post']
            channel = post_info['channel']
            button = post_info['button']
            logger.info(f"[SUCCESS] Post info retrieved successfully: post='{post.title}', channel='{channel.title}', button='{button.label}'")

            # Check if user already voted
            logger.info(f"[DEBUG] Checking if user {update.effective_user.id} already voted for post_id={post_id}")
            vote_status = await VoteFlowManager._check_user_vote_status(update.effective_user.id, post_id)
            if not vote_status['can_vote']:
                logger.warning(f"[WARN] Vote status check reported: {vote_status['message']}")
                # Inform the user clearly and stop the flow
                # Build post link if possible
                post_link = None
                if channel.username and post.chat_message_id:
                    post_link = f"https://t.me/{channel.username}/{post.chat_message_id}"
                elif post.chat_message_id:
                    internal_id = str(abs(channel.telegram_chat_id))
                    if internal_id.startswith("100"):
                        internal_id = internal_id[3:]
                    post_link = f"https://t.me/c/{internal_id}/{post.chat_message_id}"

                notice = (
                    "❌ <b>Siz bu post uchun allaqachon ovoz bergansiz.</b>\n\n" +
                    (f"🔗 <a href=\"{post_link}\">Postni ochish</a>" if post_link else "")
                )
                await VoteFlowManager._reply_text(update, context, notice, parse_mode='HTML')
                return ConversationHandler.END

            logger.info(f"[SUCCESS] User can vote, checking existing subscription status")

            # If already subscribed to all required channels, skip prompt and continue flow
            try:
                # Collect all active channels that require subscription
                with get_db_session() as db:
                    required_db_channels = db.query(Channel).filter(
                        Channel.is_active == True,
                        Channel.for_subscription == True
                    ).all()
                required_channels = [ch.telegram_chat_id for ch in required_db_channels] or [channel.telegram_chat_id]
                sub_status = await check_subscriptions(context.application, update.effective_user.id, required_channels)
                logger.info(f"[DEBUG] Pre-check subscription status (all required): {sub_status}")
                if required_channels and all(sub_status.values()):
                    logger.info("[SUCCESS] User already subscribed to all required channels. Proceeding to vote flow without prompt.")
                    state = await VoteFlowManager.process_vote_request(update, context, post_id, button_id)
                    return state if state is not None else ConversationHandler.END
            except Exception as pre_check_err:
                logger.warning(f"[WARN] Subscription pre-check failed, falling back to prompt: {pre_check_err}")

            # Not subscribed → Create subscription check UI using factory for consistent callback data
            try:
                logger.info(f"[DEBUG] Importing keyboard factory...")
                from services.keyboards_factory import get_keyboard_factory
                logger.info(f"[SUCCESS] Keyboard factory imported successfully")
                
                logger.info(f"[DEBUG] Creating keyboard with factory...")
                # Build multi-channel subscription keyboard for all required channels
                with get_db_session() as db:
                    required_db_channels = db.query(Channel).filter(
                        Channel.is_active == True,
                        Channel.for_subscription == True
                    ).all()
                channels_payload = []
                for ch in required_db_channels:
                    channels_payload.append({
                        'title': ch.title,
                        'username': ch.username,
                        'chat_id': ch.telegram_chat_id,
                        'post_message_id': post.chat_message_id if ch.id == channel.id else None
                    })
                # Fallback to the post channel if no configured subscription channels
                if not channels_payload:
                    channels_payload.append({
                        'title': channel.title,
                        'username': channel.username,
                        'chat_id': channel.telegram_chat_id,
                        'post_message_id': post.chat_message_id
                    })
                keyboard_markup = get_keyboard_factory().create_multi_subscription_check_keyboard(
                    channels=channels_payload,
                    post_id=post_id,
                    button_id=button_id
                )
                logger.info(f"[SUCCESS] Keyboard created successfully")
                
                text = (
                    f"🗳️ <b>Ovoz: {button.label}</b>\n\n"
                    f"📢 <b>Obuna talab qilinadi</b>\n\n"
                    f"Ovoz berishdan oldin quyidagi kanallarga obuna bo‘ling. So‘ng 'Obunani tekshirish' tugmasini bosing.\n\n"
                )
                logger.info(f"[SUCCESS] Text prepared successfully")
                
                logger.info(f"[DEBUG] Sending subscription check UI...")
                logger.info(f"[DEBUG] Update type: {type(update)}")
                logger.info(f"[DEBUG] Has message: {hasattr(update, 'message')}")
                logger.info(f"[DEBUG] Has callback_query: {hasattr(update, 'callback_query')}")
                
                # Try direct message sending first for debugging
                if hasattr(update, 'message') and update.message:
                    logger.info(f"[DEBUG] Using direct message reply")
                    result = await update.message.reply_text(
                        text,
                        parse_mode='HTML',
                        reply_markup=keyboard_markup
                    )
                    logger.info(f"[SUCCESS] Direct message sent successfully: {result}")
                else:
                    logger.info(f"[DEBUG] Using _reply_text method")
                    result = await VoteFlowManager._reply_text(
                        update, context, text,
                        parse_mode='HTML',
                        reply_markup=keyboard_markup
                    )
                    logger.info(f"[SUCCESS] _reply_text sent successfully: {result}")
                
                logger.info(f"[SUCCESS] Subscription check UI sent successfully")
                return ConversationHandler.END
                
            except Exception as e:
                logger.error(f"[ERROR] Error creating/sending subscription check UI: {e}", exc_info=True)
                # Try to send a simple error message
                try:
                    if hasattr(update, 'message') and update.message:
                        await update.message.reply_text(f"❌ UI yaratishda xatolik: {str(e)}")
                    else:
                        await VoteFlowManager._reply_text(update, context, f"❌ UI yaratishda xatolik: {str(e)}")
                except Exception as fallback_error:
                    logger.error(f"[ERROR] Failed to send fallback error message: {fallback_error}")
                raise
                
        except Exception as e:
            logger.error(f"[ERROR] Error in show_subscription_check: {e}", exc_info=True)
            # Try to send a simple error message
            try:
                if hasattr(update, 'message') and update.message:
                    await update.message.reply_text("❌ Obunani tekshirish oynasini ko‘rsatishda xatolik yuz berdi.")
                else:
                    await VoteFlowManager._reply_text(update, context, "❌ Obunani tekshirish oynasini ko‘rsatishda xatolik yuz berdi.")
            except Exception as fallback_error:
                logger.error(f"[ERROR] Failed to send fallback error message: {fallback_error}")
            return ConversationHandler.END

    @staticmethod
    async def check_subscriptions_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Enhanced subscription verification with rate limiting and security checks"""
        try:
            query = update.callback_query
            user = update.effective_user
            if not user:
                await query.answer("❌ Foydalanuvchi topilmadi")
                return ConversationHandler.END

            logger.info(f"[DEBUG] check_subscriptions_callback called with data: {query.data}")
            
            # Parse callback data
            try:
                parts = query.data.split(":")
                logger.info(f"[DEBUG] Callback data parts: {parts}")
                
                if len(parts) != 3:
                    logger.error(f"[ERROR] Invalid callback data format: {query.data}, expected 3 parts, got {len(parts)}")
                    await query.answer("❌ Tugma formati noto‘g‘ri", show_alert=True)
                    return ConversationHandler.END
                
                _, post_id, button_id = parts
                post_id, button_id = int(post_id), int(button_id)
                logger.info(f"[DEBUG] Parsed post_id: {post_id}, button_id: {button_id}")
                
            except (ValueError, IndexError) as e:
                logger.error(f"[ERROR] Failed to parse callback data '{query.data}': {e}")
                await query.answer("❌ Tugma formati noto‘g‘ri", show_alert=True)
                return ConversationHandler.END

            # Rate limiting check
            if check_rate_limit(user.id, "subscription_check"):
                await query.answer("⚠️ Juda ko‘p urinish. Iltimos, biroz kutib yana urinib ko‘ring.", show_alert=True)
                record_failed_attempt(user.id, "rate_limit_exceeded", "subscription_check")
                return ConversationHandler.END

            # Get post and channel information
            post_info = await VoteFlowManager._get_post_info(post_id, button_id)
            if not post_info['valid']:
                await query.answer(f"❌ {post_info['message']}")
                return ConversationHandler.END

            channel = post_info['channel']
            logger.info(f"[DEBUG] Found channel: {channel.title} (ID: {channel.id}, Telegram ID: {channel.telegram_chat_id}, Username: {channel.username})")

            # Determine all required channels for subscription (active + for_subscription)
            with get_db_session() as db:
                required_db_channels = db.query(Channel).filter(
                    Channel.is_active == True,
                    Channel.for_subscription == True
                ).all()
            required_channels = [ch.telegram_chat_id for ch in required_db_channels] or [channel.telegram_chat_id]
            logger.info(f"[DEBUG] Required channels for subscription check: {required_channels}")

            # Check subscriptions
            subscription_status = await check_subscriptions(context.application, user.id, required_channels)
            logger.info(f"[DEBUG] Subscription status: {subscription_status}")
            
            if required_channels and all(subscription_status.values()):
                logger.info(f"[SUCCESS] User {user.id} is subscribed to all required channels")
                await query.answer("✅ Obuna tasdiqlandi!")
                # Continue to vote process; ensure we return the conversation state
                state = await VoteFlowManager.process_vote_request(update, context, post_id, button_id)
                return state if state is not None else ConversationHandler.END
            else:
                logger.warning(f"[WARNING] User {user.id} is not subscribed to all channels. Status: {subscription_status}")
                await query.answer("❌ Avval barcha talab qilingan kanallarga obuna bo‘ling", show_alert=True)
                record_failed_attempt(user.id, "subscription_failed", f"Channel: {channel.title}")
                return ConversationHandler.END

        except Exception as e:
            logger.error(f"[ERROR] Error in check subscriptions: {e}", exc_info=True)
            await query.answer("❌ Xatolik. Iltimos, keyinroq urinib ko‘ring.")
            return ConversationHandler.END

    @staticmethod
    async def process_vote_request(update: Update, context: ContextTypes.DEFAULT_TYPE,
                                   post_id: int, button_id: int) -> int:
        """Process vote request with enhanced security and user experience"""
        try:
            user = update.effective_user
            # Ensure user exists in DB for downstream operations
            await VoteFlowManager._ensure_user_exists(user)
            
            # Get post and button information
            post_info = await VoteFlowManager._get_post_info(post_id, button_id)
            if not post_info['valid']:
                # Respond appropriately depending on context
                if getattr(update, 'callback_query', None):
                    await update.callback_query.answer(f"❌ {post_info['message']}")
                elif getattr(update, 'message', None):
                    await update.message.reply_text(f"❌ {post_info['message']}")
                return ConversationHandler.END

            post = post_info['post']
            button = post_info['button']
            channel = post_info['channel']

            # Get user from database
            with get_db_session() as db:
                db_user = db.query(User).filter(User.telegram_id == user.id).first()
                if not db_user:
                    await update.callback_query.answer("❌ Bazada foydalanuvchi topilmadi")
                    return ConversationHandler.END

            # Generate verification code
            code = gen_6_digit_code()
            
            # Create pending vote
            success = create_pending_vote(db_user.id, post_id, button_id, code)
            if not success:
                await update.callback_query.answer("❌ Ovoz berish so‘rovi yaratilmadi")
                return ConversationHandler.END

            # Store in context for conversation
            context.user_data['pending_vote'] = {
                "post_id": post_id,
                "button_id": button_id,
                "code": code,
                "expires_at": datetime.now(timezone.utc) + timedelta(minutes=10),
                "attempts": 0
            }

            # Show verification code (use HTML to avoid Markdown entity issues)
            # Build a link to the original post
            post_link = None
            if channel.username:
                post_link = f"https://t.me/{channel.username}/{post.chat_message_id}" if post.chat_message_id else None
            else:
                internal_id = str(abs(channel.telegram_chat_id))
                if internal_id.startswith("100"):
                    internal_id = internal_id[3:]
                post_link = f"https://t.me/c/{internal_id}/{post.chat_message_id}" if post.chat_message_id else None

            post_line = (
                f"<b>Post:</b> <a href=\"{post_link}\">ochish</a>\n" if post_link else
                f"<b>Post:</b> {post.title[:50]}{'...' if len(post.title) > 50 else ''}\n"
            )

            text = (
                "🔐 <b>Ovoz tasdiqlashi</b>\n\n"
                f"{post_line}"
                f"<b>Ovoz:</b> {button.label}\n\n"
                f"<b>Ushbu kodni kiriting:</b>\n"
                f"<code>{code}</code>\n\n"
                "⚠️ <b>Kod 10 daqiqada eskiradi</b>\n"
                "⚠️ <b>Bu kodni hech kimga bermang</b>\n\n"
                "Kodini yuqoridagidek aynan kiriting."
            )

            keyboard = [[InlineKeyboardButton("❌ Ovoz berishni bekor qilish", callback_data="cancel_vote")]]

            # Always send a fresh message to avoid edit limitations
            chat_id = update.effective_chat.id if getattr(update, 'effective_chat', None) else (
                update.callback_query.message.chat.id if getattr(update, 'callback_query', None) else None
            )
            if chat_id is None and getattr(update, 'message', None):
                chat_id = update.message.chat.id
            if chat_id is not None:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
            else:
                # Fallback if chat id cannot be resolved
                if getattr(update, 'message', None):
                    await update.message.reply_text(text, parse_mode='HTML', reply_markup=InlineKeyboardMarkup(keyboard))
                elif getattr(update, 'callback_query', None):
                    await update.callback_query.edit_message_text(text, parse_mode='HTML', reply_markup=InlineKeyboardMarkup(keyboard))
            return WAITING_FOR_CODE

        except Exception as e:
            logger.error(f"Error in process_vote_request: {e}")
            try:
                if getattr(update, 'callback_query', None):
                    await update.callback_query.answer("❌ Ovoz so‘rovini qayta ishlashda xatolik")
                elif getattr(update, 'message', None):
                    await update.message.reply_text("❌ Ovoz so‘rovini qayta ishlashda xatolik")
            except Exception:
                pass
            return ConversationHandler.END

    @staticmethod
    async def handle_voting_code(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        """Enhanced code validation with security features and user feedback"""
        try:
            user = update.effective_user
            pending = context.user_data.get("pending_vote")
            
            if not pending:
                await update.message.reply_text("❌ Kutilayotgan ovoz topilmadi. Iltimos, boshidan boshlang.")
                return ConversationHandler.END

            # Check if code has expired
            if datetime.now(timezone.utc) > pending["expires_at"]:
                await update.message.reply_text("❌ Tasdiqlash kodi eskirgan. Iltimos, qaytadan ovoz bering.")
                del context.user_data["pending_vote"]
                return ConversationHandler.END

            # Increment attempts
            pending["attempts"] += 1
            context.user_data["pending_vote"] = pending

            # Rate limiting for code attempts
            if pending["attempts"] > 5:
                await update.message.reply_text("❌ Juda ko‘p noto‘g‘ri urinish. Iltimos, qaytadan ovoz bering.")
                record_failed_attempt(user.id, "too_many_code_attempts", f"Post: {pending['post_id']}")
                del context.user_data["pending_vote"]
                return ConversationHandler.END

            # Validate code
            entered_code = update.message.text.strip()
            if entered_code != pending["code"]:
                remaining_attempts = 5 - pending["attempts"]
                await update.message.reply_text(
                    f"❌ Noto‘g‘ri kod. Sizda yana {remaining_attempts} ta urinish bor."
                )
                record_failed_attempt(user.id, "invalid_code", f"Post: {pending['post_id']}, Attempts: {pending['attempts']}")
                return WAITING_FOR_CODE

            # Code is correct - record the vote
            success = await VoteFlowManager._record_vote(user, pending["post_id"], pending["button_id"])
            
            if success:
                # Get post and button info for success message
                post_info = await VoteFlowManager._get_post_info(pending["post_id"], pending["button_id"])
                button_label = post_info['button'].label if post_info['valid'] else "Unknown"
                
                success_text = (
                    f"✅ <b>Ovoz muvaffaqiyatli yozildi!</b>\n\n"
                    f"<b>Sizning ovozingiz:</b> {button_label}\n"
                    f"<b>Kod:</b> <code>{pending['code']}</code>\n\n"
                    f"Rahmat! Ovoz yozildi."
                )
                
                await update.message.reply_text(success_text, parse_mode='HTML')
                
                # Update vote counts in the database
                update_vote_counts(pending["post_id"])
                try:
                    from utils import refresh_channel_post_keyboard
                except ImportError:
                    from ..utils import refresh_channel_post_keyboard
                refresh_channel_post_keyboard(context.application, pending["post_id"])
                
                # Clean up
                del context.user_data["pending_vote"]
                if "vote_context" in context.user_data:
                    del context.user_data["vote_context"]
                    
            else:
                await update.message.reply_text("❌ Ovoz yozilmadi. Iltimos, keyinroq yana urinib ko‘ring.")
                record_failed_attempt(user.id, "vote_recording_failed", f"Post: {pending['post_id']}")

            return ConversationHandler.END

        except Exception as e:
            logger.error(f"Error handling voting code: {e}")
            await update.message.reply_text("❌ Xatolik yuz berdi. Iltimos, keyinroq urinib ko‘ring.")
            return ConversationHandler.END

    # --- Helper Methods ---

    @staticmethod
    async def _parse_deep_link_payload(update: Update, context: ContextTypes.DEFAULT_TYPE) -> Optional[str]:
        """Parse deep link payload from various sources"""
        logger.info(f"=== DEEP LINK DEBUG START ===")
        logger.info(f"Update type: {type(update)}")
        logger.info(f"Context args: {context.args}")
        logger.info(f"Context user data: {context.user_data}")
        
        if update.message:
            logger.info(f"Message text: '{update.message.text}'")
            logger.info(f"Message entities: {update.message.entities}")
            logger.info(f"Message from: {update.message.from_user}")
            logger.info(f"Message chat: {update.message.chat}")
        else:
            logger.info("No message in update")
        
        # Try context.args first (most reliable for deep links)
        if context.args and len(context.args) > 0:
            payload = " ".join(context.args).strip()
            logger.info(f"[SUCCESS] Payload from context.args: '{payload}'")
            logger.info(f"=== DEEP LINK DEBUG END ===")
            return payload
        
        # Try parsing from message text (fallback)
        if update.message and update.message.text:
            text = update.message.text
            logger.info(f"Message text: '{text}'")
            if text.startswith("/start "):
                payload = text.split(" ", 1)[1].strip()
                logger.info(f"[SUCCESS] Payload from message text: '{payload}'")
                logger.info(f"=== DEEP LINK DEBUG END ===")
                return payload
        
        logger.warning("[ERROR] No payload found in context.args or message.text")
        logger.info(f"=== DEEP LINK DEBUG END ===")
        return None

    @staticmethod
    async def _ensure_user_exists(user) -> None:
        """Ensure user exists in database"""
        try:
            with get_db_session() as db:
                existing_user = db.query(User).filter(User.telegram_id == user.id).first()
                if not existing_user:
                    new_user = User(
                        telegram_id=user.id,
                        username=user.username,
                        first_name=user.first_name,
                        last_name=user.last_name,
                        role="user",
                        created_at=datetime.now(timezone.utc)
                    )
                    db.add(new_user)
                    db.commit()
                    logger.info(f"Created new user: {user.id}")
        except Exception as e:
            logger.error(f"Error ensuring user exists: {e}")

    @staticmethod
    async def _validate_vote_request(user_id: int, post_id: int, button_id: int) -> Dict[str, Any]:
        """Comprehensive vote request validation"""
        try:
            with get_db_session() as db:
                # Check if post exists and voting is allowed
                post = db.query(Post).filter(Post.id == post_id).first()
                if not post:
                    return {'valid': False, 'message': 'Post topilmadi'}
                
                if not post.voting_allowed:
                    return {'valid': False, 'message': 'Bu postda ovoz berish ruxsat etilmagan'}
                
                # Check if button exists and belongs to the post
                button = db.query(VoteButton).filter(
                    VoteButton.id == button_id,
                    VoteButton.post_id == post_id
                ).first()
                if not button:
                    return {'valid': False, 'message': 'Noto‘g‘ri ovoz tugmasi'}
                
                # Check if user exists
                user = db.query(User).filter(User.telegram_id == user_id).first()
                if not user:
                    return {'valid': False, 'message': 'Foydalanuvchi topilmadi'}
                
                # Check vote permissions
                can_vote, error_message, existing_vote_id = check_vote_permissions(
                    user_id, post_id, post.allow_vote_changes
                )
                
                if not can_vote:
                    return {'valid': False, 'message': error_message}
                
                return {'valid': True, 'post': post, 'button': button, 'user': user}
                
        except Exception as e:
            logger.error(f"Error validating vote request: {e}")
            return {'valid': False, 'message': 'Ovoz so‘rovini tekshirishda xatolik'}

    @staticmethod
    async def _get_post_info(post_id: int, button_id: int) -> Dict[str, Any]:
        """Get comprehensive post information"""
        try:
            logger.info(f"[DEBUG] _get_post_info called with post_id: {post_id}, button_id: {button_id}")
            
            with get_db_session() as db:
                post = db.query(Post).filter(Post.id == post_id).first()
                if not post:
                    logger.error(f"[ERROR] Post not found: {post_id}")
                    return {'valid': False, 'message': 'Post topilmadi'}
                
                logger.info(f"[DEBUG] Found post: {post.title}, channel_id: {post.channel_id}")
                
                channel = db.query(Channel).filter(Channel.id == post.channel_id).first()
                if not channel:
                    logger.error(f"[ERROR] Channel not found for post {post_id}, channel_id: {post.channel_id}")
                    return {'valid': False, 'message': 'Kanal topilmadi'}
                
                logger.info(f"[DEBUG] Found channel: {channel.title}, telegram_chat_id: {channel.telegram_chat_id}, username: {channel.username}")
                
                button = db.query(VoteButton).filter(VoteButton.id == button_id).first()
                if not button:
                    logger.error(f"[ERROR] Vote button not found: {button_id}")
                    return {'valid': False, 'message': 'Ovoz tugmasi topilmadi'}
                
                logger.info(f"[DEBUG] Found button: {button.label}")
                
                return {
                    'valid': True,
                    'post': post,
                    'channel': channel,
                    'button': button
                }
                
        except Exception as e:
            logger.error(f"[ERROR] Error getting post info: {e}", exc_info=True)
            return {'valid': False, 'message': 'Post ma’lumotlarini olishda xatolik'}

    @staticmethod
    async def _check_user_vote_status(user_id: int, post_id: int) -> Dict[str, Any]:
        """Check if user can vote on the post"""
        try:
            with get_db_session() as db:
                post = db.query(Post).filter(Post.id == post_id).first()
                if not post:
                    return {'can_vote': False, 'message': 'Post topilmadi'}
                
                user = db.query(User).filter(User.telegram_id == user_id).first()
                if not user:
                    return {'can_vote': False, 'message': 'Foydalanuvchi topilmadi'}
                
                # Check for existing vote
                existing_vote = db.query(Vote).filter(
                    Vote.user_id == user.id,
                    Vote.post_id == post_id,
                    Vote.revoked == False
                ).first()
                
                if existing_vote and not post.allow_vote_changes:
                    return {'can_vote': False, 'message': 'Siz bu post uchun allaqachon ovoz bergansiz'}
                
                return {'can_vote': True, 'existing_vote': existing_vote}
                
        except Exception as e:
            logger.error(f"Error checking user vote status: {e}")
            return {'can_vote': False, 'message': 'Ovoz holatini tekshirishda xatolik'}

    @staticmethod
    async def _record_vote(user, post_id: int, button_id: int) -> bool:
        """Record the vote with comprehensive error handling"""
        try:
            with get_db_session() as db:
                db_user = db.query(User).filter(User.telegram_id == user.id).first()
                post = db.query(Post).filter(Post.id == post_id).first()
                button = db.query(VoteButton).filter(VoteButton.id == button_id).first()
                
                if not db_user or not post or not button:
                    logger.error(f"Missing data for vote recording: user={db_user}, post={post}, button={button}")
                    return False
                
                # Check if user already voted (for vote changes)
                existing_vote = db.query(Vote).filter(
                    Vote.user_id == db_user.id,
                    Vote.post_id == post_id,
                    Vote.revoked == False
                ).first()
                
                if existing_vote:
                    if post.allow_vote_changes:
                        # Revoke existing vote
                        existing_vote.revoked = True
                        existing_vote.revoked_at = datetime.now(timezone.utc)
                        # Decrease count for old button
                        old_button = db.query(VoteButton).filter(VoteButton.id == existing_vote.vote_button_id).first()
                        if old_button and old_button.total_votes > 0:
                            old_button.total_votes -= 1
                    else:
                        logger.warning(f"User {user.id} attempted to vote twice on post {post_id}")
                        return False
                
                # Create new vote
                vote = Vote(
                    user_id=db_user.id,
                    post_id=post_id,
                    vote_button_id=button_id,
                    code=gen_6_digit_code(),
                    created_at=datetime.now(timezone.utc),
                    revoked=False,
                    previous_vote_id=existing_vote.id if existing_vote else None
                )
                
                db.add(vote)
                button.total_votes += 1
                db.commit()
                
                logger.info(f"Vote recorded: user={user.id}, post={post_id}, button={button_id}")
                return True
                
        except Exception as e:
            logger.error(f"Error recording vote: {e}")
            return False

    @staticmethod
    async def _show_welcome_message(update: Update) -> None:
        """Show welcome message for users without deep link"""
        welcome_text = (
            "Ovoz berish botiga xush kelibsiz!\n\n"
            "Bu bot kanallardagi postlar uchun ovoz berishga yordam beradi.\n\n"
            "Qanday ovoz berish mumkin:\n"
            "1. Kanalda ovoz tugmalari bo‘lgan postni toping\n"
            "2. Ovoz tugmasini bosing\n"
            "3. Kerak bo‘lsa, talab qilingan kanallarga obuna bo‘ling\n"
            "4. 6 xonali tasdiqlash kodini kiriting\n"
            "5. Sizning ovozingiz yoziladi!\n\n"
            "Buyruqlar:\n"
            "• /start - Ushbu yordam xabarini ko‘rsatish\n"
            "• /help - Batafsil yordam\n"
            "• /cancel - Joriy jarayonni bekor qilish\n\n"
            "Xususiyatlar:\n"
            "• Xavfsiz 6 xonali kod tasdiqlashi\n"
            "• Ovozlar soni real vaqt rejimida yangilanadi\n"
            "• Kanalga obunani tekshirish\n"
            "• Suiiste’molning oldini olish uchun cheklovlar"
        )
        await update.message.reply_text(welcome_text)

    @staticmethod
    async def _reply_text(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, **kwargs):
        """Universal reply method that works with both messages and callback queries"""
        try:
            if getattr(update, 'message', None):
                return await update.message.reply_text(text, **kwargs)
            elif getattr(update, 'callback_query', None):
                try:
                    await update.callback_query.answer()
                    return await update.callback_query.edit_message_text(text, **kwargs)
                except Exception as e:
                    logger.warning(f"Failed to edit message, sending new message: {e}")
                    chat_id = update.callback_query.message.chat.id
                    return await context.bot.send_message(chat_id=chat_id, text=text, **kwargs)
            else:
                logger.error("No message or callback query found in update")
                return None
        except Exception as e:
            logger.error(f"Error in _reply_text: {e}", exc_info=True)
            # Try to send a fallback message
            try:
                if hasattr(update, 'message') and update.message:
                    return await update.message.reply_text("Xatolik yuz berdi. Iltimos, keyinroq urinib ko‘ring.")
                elif hasattr(update, 'callback_query') and update.callback_query:
                    await update.callback_query.answer("Xatolik yuz berdi", show_alert=True)
            except Exception as fallback_error:
                logger.error(f"Failed to send fallback message: {fallback_error}")
            return None

    @staticmethod
    async def show_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Show comprehensive help information for users."""
        try:
            help_text = (
                "Ovoz berish botidan foydalanish bo‘yicha yordam\n\n"
                "Buyruqlar:\n"
                "• /start - Botni ishga tushirish va deep linklarni qayta ishlash\n"
                "• /help - Ushbu yordam xabarini ko‘rsatish\n"
                "• /cancel - Joriy jarayonni bekor qilish\n\n"
                "Qanday ovoz berish mumkin:\n"
                "1. Kanalda ovoz tugmalari bo‘lgan postni toping\n"
                "2. Ovoz tugmasini bosing\n"
                "3. Kerak bo‘lsa, talab qilingan kanallarga obuna bo‘ling\n"
                "4. 6 xonali tasdiqlash kodini kiriting\n"
                "5. Sizning ovozingiz yoziladi!\n\n"
                "Xavfsizlik imkoniyatlari:\n"
                "• 6 xonali tasdiqlash kodlari\n"
                "• Kod 10 daqiqada eskiradi\n"
                "• Cheklovlar orqali himoya\n"
                "• Obunani tekshirish\n"
                "• Ovoz o‘zgartirishni qo‘llab-quvvatlash (agar yoqilgan bo‘lsa)\n\n"
                "Muammolarni bartaraf etish:\n"
                "• Kod ishlamasa, qaytadan ovoz bering\n"
                "• Kerakli kanallarga obuna bo‘lganingizga ishonch hosil qiling\n"
                "• Muammoga duch kelsangiz, admin bilan bog‘laning\n\n"
                "Yordam kerakmi? Muammo bo‘lsa, admin bilan bog‘laning."
            )
            
            await update.message.reply_text(help_text)
            
        except Exception as e:
            logger.error(f"Error in help command: {e}")
            await update.message.reply_text(
                "Xatolik yuz berdi. Iltimos, keyinroq urinib ko‘ring."
            )


# Callback handlers for conversation flow
async def cancel_vote_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle vote cancellation."""
    try:
        # Clear any stored vote context
        if 'vote_context' in context.user_data:
            del context.user_data['vote_context']
        
        if 'pending_vote' in context.user_data:
            del context.user_data['pending_vote']
        
        await VoteFlowManager._reply_text(
            update, context,
            "❌ <b>Ovoz bekor qilindi</b>\n\nIstalgan vaqtda qayta boshlashingiz mumkin.",
            parse_mode='HTML'
        )
        
        return ConversationHandler.END
        
    except Exception as e:
        logger.error(f"Error in cancel vote callback: {e}")
        return ConversationHandler.END


def register_vote_handlers(application):
    """Register all vote-related handlers with enhanced conversation management"""
    from telegram.ext import ConversationHandler, CommandHandler, MessageHandler, CallbackQueryHandler, filters

    # Enhanced conversation handler for voting flow
    vote_conversation_handler = ConversationHandler(
        entry_points=[
            CommandHandler("start", VoteFlowManager.start_with_deep_link),
            CallbackQueryHandler(VoteFlowManager.check_subscriptions_callback, pattern="^check_subs:")
        ],
        states={
            WAITING_FOR_CODE: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    VoteFlowManager.handle_voting_code
                )
            ]
        },
        fallbacks=[
            CommandHandler("cancel", cancel_vote_callback),
            CallbackQueryHandler(cancel_vote_callback, pattern="^cancel_vote$")
        ],
        per_message=False,
        per_chat=True,
        per_user=True,
        allow_reentry=True
    )

    # Register handlers
    application.add_handler(vote_conversation_handler)
    application.add_handler(CommandHandler("help", VoteFlowManager.show_help))
    
    logger.info("Vote handlers registered successfully")
