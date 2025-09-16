"""
Voting control handlers for stopping, restarting, and updating vote counts.
"""

import logging
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from .base import (
    _reply_text, get_db_session, Post, VoteButton, Channel,
    is_admin, require_role
)

# Import utility functions from the main utils module
try:
    from ...utils import update_vote_counts
except ImportError:
    from utils import update_vote_counts

logger = logging.getLogger(__name__)


def escape_markdown(text: str) -> str:
    """Escape Markdown special characters in text."""
    if not isinstance(text, str):
        return text
    for ch in ['*', '_', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']:
        text = text.replace(ch, f'\\{ch}')
    return text

@require_role("admin")
async def stop_voting_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the /stop_voting command."""
    try:
        user = update.effective_user
        if not is_admin(user.id):
            await _reply_text(update, context, "❌ You don't have admin permissions.")
            return

        # Get posts with active voting
        with get_db_session() as db:
            active_posts = db.query(Post).filter(
                Post.voting_allowed == True,
                Post.is_sent == True
            ).all()

        if not active_posts:
            text = "⏹️ **Stop Voting**\n\nNo posts with active voting found."
            keyboard = [[InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]]
        else:
            text = "⏹️ **Stop Voting**\n\nSelect a post to stop voting, or stop all posts:"
            keyboard = []

            # Add "Stop All Posts" option
            keyboard.append([InlineKeyboardButton("⏹️ Stop All Posts", callback_data="stop_voting:all")])

            # Add individual posts (limit to 10 to avoid too many buttons)
            for post in active_posts[:10]:
                # Get channel info for display
                channel_title = "Unknown"
                with get_db_session() as db2:
                    channel = db2.query(Channel).filter(Channel.id == post.channel_id).first()
                    if channel:
                        channel_title = channel.title

                # Truncate post title for display
                post_title = post.title[:25] + "..." if len(post.title) > 25 else post.title
                
                keyboard.append([
                    InlineKeyboardButton(
                        f"📝 {post_title}",
                        callback_data=f"stop_vote:post:{post.id}"
                    )
                ])

            # If there are more than 10 posts, add a note
            if len(active_posts) > 10:
                keyboard.append([InlineKeyboardButton("📄 More posts available...", callback_data="stop_voting:more")])

            keyboard.append([InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")])

        await _reply_text(
            update, context, text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in stop voting command: {e}")
        await _reply_text(update, context, "❌ An error occurred. Please try again.")


async def stop_voting_channel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle stopping voting for a specific channel."""
    try:
        query = update.callback_query
        channel_id = int(query.data.split(":")[2])

        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.id == channel_id).first()
            if not channel:
                await query.answer("❌ Channel not found")
                return

            # Get posts in this channel with active voting
            posts = db.query(Post).filter(
                Post.channel_id == channel_id,
                Post.voting_allowed == True,
                Post.is_sent == True
            ).all()

            if not posts:
                await query.answer("❌ No active voting posts in this channel")
                return

            # Stop voting on all posts
            for post in posts:
                post.voting_allowed = False
                post.updated_at = datetime.now()

            db.commit()

            # Capture values before session closes to avoid detached access
            posts_count = len(posts)
            channel_title_safe = escape_markdown(channel.title)

        await query.answer(f"✅ Stopped voting on {posts_count} posts in {channel_title_safe}")

        # Show confirmation
        text = (
            f"⏹️ **Voting Stopped**\n\n"
            f"Successfully stopped voting on **{posts_count} posts** in **{channel_title_safe}**.\n\n"
            f"Users can no longer vote on these posts until voting is restarted."
        )

        keyboard = [
            [InlineKeyboardButton("▶️ Restart Voting", callback_data=f"restart_voting:channel:{channel_id}")],
            [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in stop voting channel callback: {e}")
        await query.answer("❌ An error occurred")


async def stop_all_posts_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle stopping voting for all posts."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            # Get all posts with active voting
            active_posts = db.query(Post).filter(
                Post.voting_allowed == True,
                Post.is_sent == True
            ).all()

            if not active_posts:
                await query.answer("❌ No active voting posts found")
                return

            # Stop voting on all posts
            for post in active_posts:
                post.voting_allowed = False
                post.updated_at = datetime.now()

            db.commit()
            posts_count = len(active_posts)

        await query.answer(f"✅ Stopped voting on {posts_count} posts")

        # Show confirmation
        text = (
            f"⏹️ **Voting Stopped**\n\n"
            f"Successfully stopped voting on **{posts_count} posts**.\n\n"
            f"Users can no longer vote on any posts until voting is restarted.\n\n"
            f"**Stopped at:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )

        keyboard = [
            [InlineKeyboardButton("▶️ Restart All Voting", callback_data="restart_voting:all")],
            [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in stop all posts callback: {e}")
        await query.answer("❌ An error occurred")


async def stop_vote_for_post_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle stopping voting for a specific post."""
    try:
        query = update.callback_query
        post_id = int(query.data.split(":")[2])

        with get_db_session() as db:
            post = db.query(Post).filter(Post.id == post_id).first()
            if not post:
                await query.answer("❌ Post not found")
                return

            if not post.voting_allowed:
                await query.answer("❌ Voting is already stopped for this post")
                return

            # Stop voting
            post.voting_allowed = False
            post.updated_at = datetime.now()
            db.commit()

        await query.answer("✅ Voting stopped for this post")

        # Show confirmation
        text = (
            f"⏹️ **Voting Stopped**\n\n"
            f"Successfully stopped voting on post: **{escape_markdown(post.title)}**\n\n"
            f"Users can no longer vote on this post until voting is restarted.\n\n"
            f"**Channel:** {escape_markdown(post.channel.title) if post.channel else 'Unknown'}\n"
            f"**Stopped at:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )

        keyboard = [
            [InlineKeyboardButton("▶️ Restart Voting", callback_data=f"restart_vote:post:{post_id}")],
            [InlineKeyboardButton("📝 View Post Details", callback_data=f"edit:post:{post_id}")],
            [InlineKeyboardButton("🔙 Back to Posts", callback_data="admin:posts")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in stop vote for post callback: {e}")
        await query.answer("❌ An error occurred")


@require_role("admin")
async def restart_voting_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the /restart_voting command."""
    try:
        user = update.effective_user
        if not is_admin(user.id):
            await _reply_text(update, context, "❌ You don't have admin permissions.")
            return

        # Get posts with stopped voting
        with get_db_session() as db:
            stopped_posts = db.query(Post).filter(
                Post.voting_allowed == False,
                Post.is_sent == True
            ).all()

        if not stopped_posts:
            text = "▶️ **Restart Voting**\n\nNo posts with stopped voting found."
            keyboard = [[InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]]
        else:
            text = "▶️ **Restart Voting**\n\nSelect a post to restart voting, or restart all posts:"
            keyboard = []

            # Add "Restart All Posts" option
            keyboard.append([InlineKeyboardButton("▶️ Restart All Posts", callback_data="restart_voting:all")])

            # Add individual posts (limit to 10 to avoid too many buttons)
            for post in stopped_posts[:10]:
                # Get channel info for display
                channel_title = "Unknown"
                with get_db_session() as db2:
                    channel = db2.query(Channel).filter(Channel.id == post.channel_id).first()
                    if channel:
                        channel_title = channel.title

                # Truncate post title for display
                post_title = post.title[:25] + "..." if len(post.title) > 25 else post.title
                
                keyboard.append([
                    InlineKeyboardButton(
                        f"📝 {post_title}",
                        callback_data=f"restart_vote:post:{post.id}"
                    )
                ])

            # If there are more than 10 posts, add a note
            if len(stopped_posts) > 10:
                keyboard.append([InlineKeyboardButton("📄 More posts available...", callback_data="restart_voting:more")])

            keyboard.append([InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")])

        await _reply_text(
            update, context, text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in restart voting command: {e}")
        await _reply_text(update, context, "❌ An error occurred. Please try again.")


async def restart_voting_channel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle restarting voting for a specific channel."""
    try:
        query = update.callback_query
        channel_id = int(query.data.split(":")[2])

        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.id == channel_id).first()
            if not channel:
                await query.answer("❌ Channel not found")
                return

            # Get posts in this channel with stopped voting
            posts = db.query(Post).filter(
                Post.channel_id == channel_id,
                Post.voting_allowed == False,
                Post.is_sent == True
            ).all()

            if not posts:
                await query.answer("❌ No stopped voting posts in this channel")
                return

            # Restart voting on all posts
            for post in posts:
                post.voting_allowed = True
                post.updated_at = datetime.now()

            db.commit()

            posts_count = len(posts)
            channel_title_safe = escape_markdown(channel.title)

        await query.answer(f"✅ Restarted voting on {posts_count} posts in {channel_title_safe}")

        # Show confirmation
        text = (
            f"▶️ **Voting Restarted**\n\n"
            f"Successfully restarted voting on **{posts_count} posts** in **{channel_title_safe}**.\n\n"
            f"Users can now vote on these posts again."
        )

        keyboard = [
            [InlineKeyboardButton("⏹️ Stop Voting", callback_data=f"stop_voting:channel:{channel_id}")],
            [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in restart voting channel callback: {e}")
        await query.answer("❌ An error occurred")


async def restart_all_posts_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle restarting voting for all posts."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            # Get all posts with stopped voting
            stopped_posts = db.query(Post).filter(
                Post.voting_allowed == False,
                Post.is_sent == True
            ).all()

            if not stopped_posts:
                await query.answer("❌ No stopped voting posts found")
                return

            # Restart voting on all posts
            for post in stopped_posts:
                post.voting_allowed = True
                post.updated_at = datetime.now()

            db.commit()
            posts_count = len(stopped_posts)

        await query.answer(f"✅ Restarted voting on {posts_count} posts")

        # Show confirmation
        text = (
            f"▶️ **Voting Restarted**\n\n"
            f"Successfully restarted voting on **{posts_count} posts**.\n\n"
            f"Users can now vote on all posts again.\n\n"
            f"**Restarted at:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )

        keyboard = [
            [InlineKeyboardButton("⏹️ Stop All Voting", callback_data="stop_voting:all")],
            [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in restart all posts callback: {e}")
        await query.answer("❌ An error occurred")


async def restart_vote_for_post_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle restarting voting for a specific post."""
    try:
        query = update.callback_query
        post_id = int(query.data.split(":")[2])

        with get_db_session() as db:
            post = db.query(Post).filter(Post.id == post_id).first()
            if not post:
                await query.answer("❌ Post not found")
                return

            if post.voting_allowed:
                await query.answer("❌ Voting is already active for this post")
                return

            # Restart voting
            post.voting_allowed = True
            post.updated_at = datetime.now()
            db.commit()

        await query.answer("✅ Voting restarted for this post")

        # Show confirmation
        text = (
            f"▶️ **Voting Restarted**\n\n"
            f"Successfully restarted voting on post: **{escape_markdown(post.title)}**\n\n"
            f"Users can now vote on this post again.\n\n"
            f"**Channel:** {escape_markdown(post.channel.title) if post.channel else 'Unknown'}\n"
            f"**Restarted at:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )

        keyboard = [
            [InlineKeyboardButton("⏹️ Stop Voting", callback_data=f"stop_vote:post:{post_id}")],
            [InlineKeyboardButton("📝 View Post Details", callback_data=f"edit:post:{post_id}")],
            [InlineKeyboardButton("🔙 Back to Posts", callback_data="admin:posts")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in restart vote for post callback: {e}")
        await query.answer("❌ An error occurred")


@require_role("admin")
async def stop_voting_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle stop voting callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data.startswith("stop_voting:channel:"):
            await stop_voting_channel_callback(update, context)
        elif data.startswith("stop_voting:all"):
            await stop_all_posts_callback(update, context)
        elif data.startswith("stop_vote:post:"):
            await stop_vote_for_post_callback(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in stop voting callback handler: {e}")
        await query.answer("❌ An error occurred")


async def restart_voting_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle restart voting callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data.startswith("restart_voting:channel:"):
            await restart_voting_channel_callback(update, context)
        elif data.startswith("restart_voting:all"):
            await restart_all_posts_callback(update, context)
        elif data.startswith("restart_vote:post:"):
            await restart_vote_for_post_callback(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in restart voting callback handler: {e}")
        await query.answer("❌ An error occurred")


async def update_counts_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle update counts callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data.startswith("update_counts:post:"):
            await update_counts_for_post_callback(update, context)
        elif data.startswith("update_counts:channel:"):
            await update_counts_channel_callback(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in update counts callback handler: {e}")
        await query.answer("❌ An error occurred")


@require_role("admin")
async def update_counts_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the /update_counts command."""
    try:
        user = update.effective_user
        if not is_admin(user.id):
            await _reply_text(update, context, "❌ You don't have admin permissions.")
            return

        # Get posts with vote buttons
        with get_db_session() as db:
            posts_with_buttons = db.query(Post).join(VoteButton).distinct().all()

        if not posts_with_buttons:
            text = "🔄 **Update Vote Counts**\n\nNo posts with vote buttons found."
            keyboard = [[InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]]
        else:
            text = "🔄 **Update Vote Counts**\n\nSelect a channel to update vote counts:"
            keyboard = []

            # Group posts by channel
            channels = {}
            for post in posts_with_buttons:
                channels.setdefault(post.channel_id, []).append(post)

            with get_db_session() as db2:
                for channel_id, posts in channels.items():
                    channel = db2.query(Channel).filter(Channel.id == channel_id).first()
                    if channel:
                        keyboard.append([
                            InlineKeyboardButton(
                                f"📢 {channel.title} ({len(posts)} posts)",
                                callback_data=f"update_counts:channel:{channel_id}"
                            )
                        ])

            keyboard.append([InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")])

        await _reply_text(
            update, context, text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in update counts command: {e}")
        await _reply_text(update, context, "❌ An error occurred. Please try again.")


async def update_counts_channel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle updating vote counts for a specific channel."""
    try:
        query = update.callback_query
        channel_id = int(query.data.split(":")[2])

        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.id == channel_id).first()
            if not channel:
                await query.answer("❌ Channel not found")
                return

            # Get posts in this channel with vote buttons
            posts = db.query(Post).filter(Post.channel_id == channel_id).join(VoteButton).distinct().all()

            if not posts:
                await query.answer("❌ No posts with vote buttons in this channel")
                return

            # Update vote counts for all posts
            updated_count = 0
            for post in posts:
                if update_vote_counts(post.id):
                    updated_count += 1

        await query.answer(f"✅ Updated vote counts for {updated_count} posts in {channel.title}")

        # Show confirmation
        text = (
            f"🔄 **Vote Counts Updated**\n\n"
            f"Successfully updated vote counts for **{updated_count} posts** in **{escape_markdown(channel.title)}**.\n\n"
            f"Vote counts are now synchronized with the database."
        )

        keyboard = [
            [InlineKeyboardButton("🔄 Update Again", callback_data=f"update_counts:channel:{channel_id}")],
            [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]
        ]

        try:
            await query.edit_message_text(
                text,
                parse_mode='Markdown',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        except Exception as edit_error:
            # Handle "Message is not modified" error gracefully
            err_text = str(edit_error).lower()
            if "message is not modified" in err_text or "not modified" in err_text:
                logger.info(f"No changes in message for channel {channel_id}; skipping update")
                await query.answer("✅ Vote counts updated (no changes needed)")
            else:
                logger.error(f"Error editing message for channel {channel_id}: {edit_error}")
                await query.answer("❌ Error updating message")

    except Exception as e:
        logger.error(f"Error in update counts channel callback: {e}")
        await query.answer("❌ An error occurred")


async def update_counts_for_post_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle updating vote counts for a specific post."""
    try:
        query = update.callback_query
        post_id = int(query.data.split(":")[2])

        with get_db_session() as db:
            post = db.query(Post).filter(Post.id == post_id).first()
            if not post:
                await query.answer("❌ Post not found")
                return

            # Update vote counts
            success = update_vote_counts(post_id)

        if success:
            await query.answer("✅ Vote counts updated for this post")

            # Show confirmation
            text = (
                f"🔄 **Vote Counts Updated**\n\n"
                f"Successfully updated vote counts for post: **{escape_markdown(post.title)}**\n\n"
                f"Vote counts are now synchronized with the database."
            )

            keyboard = [
                [InlineKeyboardButton("🔄 Update Again", callback_data=f"update_counts:post:{post_id}")],
                [InlineKeyboardButton("🔙 Back to Posts", callback_data="admin:posts")]
            ]

            try:
                await query.edit_message_text(
                    text,
                    parse_mode='Markdown',
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
            except Exception as edit_error:
                # Handle "Message is not modified" error gracefully
                err_text = str(edit_error).lower()
                if "message is not modified" in err_text or "not modified" in err_text:
                    logger.info(f"No changes in message for post {post_id}; skipping update")
                    await query.answer("✅ Vote counts updated (no changes needed)")
                else:
                    logger.error(f"Error editing message for post {post_id}: {edit_error}")
                    await query.answer("❌ Error updating message")
        else:
            await query.answer("❌ Failed to update vote counts")

    except Exception as e:
        logger.error(f"Error in update counts for post callback: {e}")
        await query.answer("❌ An error occurred")
