"""
Statistics and analytics handlers for admin functions.
"""

import logging
import io
from datetime import datetime, timedelta
from typing import Optional
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import ContextTypes

from .base import (
    _reply_text, get_db_session, User, Post, VoteButton, Vote, Channel,
    is_admin, require_role
)

# Import utility functions from the main utils module
try:
    from ...utils import votes_to_csv, analytics_to_csv
except ImportError:
    from utils import votes_to_csv, analytics_to_csv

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
async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the /stats command."""
    try:
        user = update.effective_user
        if not is_admin(user.id):
            await _reply_text(update, context, "❌ You don't have admin permissions.")
            return

        # Get overall statistics
        with get_db_session() as db:
            total_posts = db.query(Post).count()
            total_votes = db.query(Vote).count()
            total_users = db.query(User).count()
            active_channels = db.query(Channel).filter(Channel.is_active == True).count()

            # Get recent activity (last 7 days)
            week_ago = datetime.now() - timedelta(days=7)
            recent_posts = db.query(Post).filter(Post.created_at >= week_ago).count()
            recent_votes = db.query(Vote).filter(Vote.created_at >= week_ago).count()

        text = (
            "📊 **Voting Bot Statistics**\n\n"
            f"**Overall Stats:**\n"
            f"• Total Posts: {total_posts}\n"
            f"• Total Votes: {total_votes}\n"
            f"• Total Users: {total_users}\n"
            f"• Active Channels: {active_channels}\n\n"
            f"**Last 7 Days:**\n"
            f"• New Posts: {recent_posts}\n"
            f"• New Votes: {recent_votes}\n\n"
            "Select an option for detailed statistics:"
        )

        keyboard = [
            [InlineKeyboardButton("📈 Overall Analytics", callback_data="stats:overall")],
            [InlineKeyboardButton("📊 Channel Stats", callback_data="stats:channels")],
            [InlineKeyboardButton("📥 Export Data", callback_data="stats:export")],
            [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]
        ]

        await _reply_text(
            update, context, text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in stats command: {e}")
        await _reply_text(update, context, "❌ An error occurred. Please try again.")


async def stats_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle statistics callback queries."""
    try:
        query = update.callback_query
        data = query.data

        if data == "stats:overall":
            await stats_overall_command(update, context)
        elif data == "stats:channels":
            await stats_channel_callback(update, context)
        elif data == "stats:export":
            await export_stats_data(update, context)
        elif data == "stats:back":
            await stats_command(update, context)
        elif data.startswith("stats:channel:"):
            await show_channel_stats(update, context, int(data.split(":")[2]))
        elif data.startswith("stats:post:"):
            await show_post_stats(update, context, int(data.split(":")[2]))
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in stats callback handler: {e}")
        await query.answer("❌ An error occurred")


async def stats_inline_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline statistics callbacks."""
    try:
        query = update.callback_query
        data = query.data

        if data == "stats:overall":
            await stats_overall_command(update, context)
        elif data == "stats:channels":
            await stats_channel_callback(update, context)
        elif data == "stats:export":
            await export_stats_data(update, context)
        elif data == "stats:back":
            await stats_command(update, context)
        elif data.startswith("stats:channel:"):
            await show_channel_stats(update, context, int(data.split(":")[2]))
        elif data.startswith("stats:post:"):
            await show_post_stats(update, context, int(data.split(":")[2]))
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in stats inline handler: {e}")
        await query.answer("❌ An error occurred")


async def stats_overall_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show overall statistics."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            # Get detailed statistics
            total_posts = db.query(Post).count()
            total_votes = db.query(Vote).count()
            total_users = db.query(User).count()
            active_channels = db.query(Channel).filter(Channel.is_active == True).count()

            # Get voting statistics
            posts_with_votes = db.query(Post).join(Vote).distinct().count()
            avg_votes_per_post = total_votes / total_posts if total_posts > 0 else 0

            # Get recent activity
            week_ago = datetime.now() - timedelta(days=7)
            month_ago = datetime.now() - timedelta(days=30)

            recent_posts = db.query(Post).filter(Post.created_at >= week_ago).count()
            recent_votes = db.query(Vote).filter(Vote.created_at >= week_ago).count()
            month_posts = db.query(Post).filter(Post.created_at >= month_ago).count()
            month_votes = db.query(Vote).filter(Vote.created_at >= month_ago).count()

            # Get top posts by votes
            top_posts = db.query(Post).join(VoteButton).order_by(VoteButton.total_votes.desc()).limit(5).all()

        text = (
            "📈 **Overall Analytics**\n\n"
            f"**General Statistics:**\n"
            f"• Total Posts: {total_posts}\n"
            f"• Total Votes: {total_votes}\n"
            f"• Total Users: {total_users}\n"
            f"• Active Channels: {active_channels}\n"
            f"• Posts with Votes: {posts_with_votes}\n"
            f"• Avg Votes per Post: {avg_votes_per_post:.1f}\n\n"
            f"**Recent Activity:**\n"
            f"• Last 7 Days: {recent_posts} posts, {recent_votes} votes\n"
            f"• Last 30 Days: {month_posts} posts, {month_votes} votes\n\n"
        )

        if top_posts:
            text += "**Top Posts by Votes:**\n"
            for i, post in enumerate(top_posts, 1):
                # Get vote buttons within the session to avoid lazy loading issues
                post_buttons = db.query(VoteButton).filter(VoteButton.post_id == post.id).all()
                total_votes = sum(button.total_votes for button in post_buttons)
                # Escape special characters in post title to prevent Markdown parsing errors
                safe_title = escape_markdown(post.title[:30])
                text += f"{i}. {safe_title}{'...' if len(post.title) > 30 else ''} ({total_votes} votes)\n"

        keyboard = [
            [InlineKeyboardButton("📊 Channel Breakdown", callback_data="stats:channels")],
            [InlineKeyboardButton("📥 Export Data", callback_data="stats:export")],
            [InlineKeyboardButton("🔙 Back to Stats", callback_data="stats:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in stats overall command: {e}")
        await query.answer("❌ An error occurred")


async def stats_channel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show channel statistics."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            channels = db.query(Channel).filter(Channel.is_active == True).all()

            if not channels:
                text = "📊 **Channel Statistics**\n\nNo active channels found."
                keyboard = [[InlineKeyboardButton("🔙 Back to Stats", callback_data="stats:back")]]
            else:
                text = "📊 **Channel Statistics**\n\nSelect a channel for detailed stats:"
                keyboard = []

                for channel in channels:
                    # Get channel stats
                    posts_count = db.query(Post).filter(Post.channel_id == channel.id).count()
                    votes_count = db.query(Vote).join(Post).filter(Post.channel_id == channel.id).count()

                    button_text = f"📢 {channel.title} ({posts_count} posts, {votes_count} votes)"
                    keyboard.append([
                        InlineKeyboardButton(button_text, callback_data=f"stats:channel:{channel.id}")
                    ])

                keyboard.append([InlineKeyboardButton("🔙 Back to Stats", callback_data="stats:back")])

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in stats channel callback: {e}")
        await query.answer("❌ An error occurred")


async def show_channel_stats(update: Update, context: ContextTypes.DEFAULT_TYPE, channel_id: int) -> None:
    """Show detailed statistics for a specific channel."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            channel = db.query(Channel).filter(Channel.id == channel_id).first()
            if not channel:
                await query.answer("❌ Channel not found")
                return

            # Get channel posts
            posts = db.query(Post).filter(Post.channel_id == channel_id).order_by(Post.created_at.desc()).all()

            # Calculate statistics
            total_posts = len(posts)
            total_votes = db.query(Vote).join(Post).filter(Post.channel_id == channel_id).count()
            posts_with_votes = db.query(Post).join(Vote).filter(Post.channel_id == channel_id).distinct().count()

            # Get recent activity
            week_ago = datetime.now() - timedelta(days=7)
            recent_posts = db.query(Post).filter(
                Post.channel_id == channel_id,
                Post.created_at >= week_ago
            ).count()
            recent_votes = db.query(Vote).join(Post).filter(
                Post.channel_id == channel_id,
                Vote.created_at >= week_ago
            ).count()

            # Get top posts in this channel
            top_posts = db.query(Post).filter(Post.channel_id == channel_id).join(VoteButton).order_by(VoteButton.total_votes.desc()).limit(5).all()

        # Escape special characters in channel title to prevent Markdown parsing errors
        safe_channel_title = escape_markdown(channel.title)
        
        text = (
            f"📊 **{safe_channel_title} Statistics**\n\n"
            f"**General Stats:**\n"
            f"• Total Posts: {total_posts}\n"
            f"• Total Votes: {total_votes}\n"
            f"• Posts with Votes: {posts_with_votes}\n"
            f"• Avg Votes per Post: {total_votes / total_posts if total_posts > 0 else 0:.1f}\n\n"
            f"**Recent Activity (7 days):**\n"
            f"• New Posts: {recent_posts}\n"
            f"• New Votes: {recent_votes}\n\n"
        )

        if top_posts:
            text += "**Top Posts in Channel:**\n"
            for i, post in enumerate(top_posts, 1):
                # Get vote buttons within the session to avoid lazy loading issues
                post_buttons = db.query(VoteButton).filter(VoteButton.post_id == post.id).all()
                total_votes = sum(button.total_votes for button in post_buttons)
                # Escape special characters in post title to prevent Markdown parsing errors
                safe_title = escape_markdown(post.title[:30])
                text += f"{i}. {safe_title}{'...' if len(post.title) > 30 else ''} ({total_votes} votes)\n"

        keyboard = [
            [InlineKeyboardButton("📊 All Channels", callback_data="stats:channels")],
            [InlineKeyboardButton("📈 Overall Stats", callback_data="stats:overall")],
            [InlineKeyboardButton("🔙 Back to Stats", callback_data="stats:back")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show channel stats: {e}")
        await query.answer("❌ An error occurred")


async def show_post_stats(update: Update, context: ContextTypes.DEFAULT_TYPE, post_id: int) -> None:
    """Show detailed statistics for a specific post."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            post = db.query(Post).filter(Post.id == post_id).first()
            if not post:
                await query.answer("❌ Post not found")
                return

            # Get vote buttons and their statistics
            buttons = db.query(VoteButton).filter(VoteButton.post_id == post_id).all()
            total_votes = sum(button.total_votes for button in buttons)

            # Get vote details
            votes = db.query(Vote).filter(Vote.post_id == post_id).all()
            unique_voters = len(set(vote.user_id for vote in votes))

            # Get recent votes
            week_ago = datetime.now() - timedelta(days=7)
            recent_votes = db.query(Vote).filter(
                Vote.post_id == post_id,
                Vote.created_at >= week_ago
            ).count()

        # Escape special characters to prevent Markdown parsing errors
        safe_post_title = escape_markdown(post.title)
        safe_channel_title = escape_markdown(post.channel.title) if post.channel else 'Unknown'
        
        text = (
            f"📊 **Post Statistics**\n\n"
            f"**Post:** {safe_post_title}\n"
            f"**Channel:** {safe_channel_title}\n"
            f"**Status:** {'✅ Sent' if post.is_sent else '⏳ Draft'}\n"
            f"**Created:** {post.created_at.strftime('%Y-%m-%d %H:%M')}\n\n"
            f"**Voting Statistics:**\n"
            f"• Total Votes: {total_votes}\n"
            f"• Unique Voters: {unique_voters}\n"
            f"• Recent Votes (7 days): {recent_votes}\n\n"
        )

        if buttons:
            text += "**Vote Breakdown:**\n"
            for button in buttons:
                percentage = (button.total_votes / total_votes * 100) if total_votes > 0 else 0
                text += f"• {button.label}: {button.total_votes} votes ({percentage:.1f}%)\n"

        keyboard = [
            [InlineKeyboardButton("🔄 Update Counts", callback_data=f"updatecounts:post:{post_id}")],
            [InlineKeyboardButton("📊 Channel Stats", callback_data=f"stats:channel:{post.channel_id}")],
            [InlineKeyboardButton("🔙 Back to Posts", callback_data="admin:posts")]
        ]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in show post stats: {e}")
        await query.answer("❌ An error occurred")


async def export_stats_data(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Export statistics data as CSV files."""
    try:
        query = update.callback_query

        # Generate CSV data (no parameters needed for overall export)
        votes_csv = votes_to_csv()
        analytics_csv = analytics_to_csv()

        # Check if CSV generation was successful
        if votes_csv is None or analytics_csv is None:
            await query.answer("❌ Failed to generate CSV data")
            await query.edit_message_text(
                "❌ **Export Failed**\n\n"
                "Unable to generate CSV data. Please try again later.",
                parse_mode='Markdown'
            )
            return

        # Create file objects
        votes_file = io.BytesIO(votes_csv.encode('utf-8'))
        votes_file.name = f"votes_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        analytics_file = io.BytesIO(analytics_csv.encode('utf-8'))
        analytics_file.name = f"analytics_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        # Send files
        await context.bot.send_document(
            chat_id=query.from_user.id,
            document=InputFile(votes_file, filename=votes_file.name),
            caption="📊 **Votes Export**\n\nComplete voting data in CSV format."
        )

        await context.bot.send_document(
            chat_id=query.from_user.id,
            document=InputFile(analytics_file, filename=analytics_file.name),
            caption="📈 **Analytics Export**\n\nDetailed analytics data in CSV format."
        )

        await query.answer("✅ Data exported successfully! Check your private messages.")

        # Show back button
        keyboard = [[InlineKeyboardButton("🔙 Back to Stats", callback_data="stats:back")]]
        await query.edit_message_text(
            "📥 **Data Export Complete**\n\n"
            "The CSV files have been sent to your private messages.",
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception as e:
        logger.error(f"Error in export stats data: {e}")
        await query.answer("❌ Failed to export data")
        await query.edit_message_text(
            "❌ **Export Failed**\n\n"
            "Unable to export data. Please try again later.",
            parse_mode='Markdown'
        )
