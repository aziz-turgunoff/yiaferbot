"""
Voting sets management handlers for creating and managing voting button sets.
"""

import logging
import json
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler

from .base import (
    _reply_text, CREATING_VOTING_SET, SETTING_VOTING_SET_NAME, 
    SETTING_VOTING_SET_BUTTONS,
    get_db_session, VotingSet, is_admin, require_role, User, Post
)

logger = logging.getLogger(__name__)


@require_role("admin")
async def voting_sets_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle voting sets callback queries."""
    try:
        query = update.callback_query
        data = query.data

        # Check if called from admin panel with action in context
        if context.user_data.get('voting_sets_action') == 'list':
            context.user_data.pop('voting_sets_action', None)  # Clear the flag
            await list_voting_sets(update, context)
            return

        if data == "voting_sets:list":
            await list_voting_sets(update, context)
        elif data == "voting_sets:create":
            await start_voting_set_creation(update, context)
        elif data.startswith("voting_sets:view:"):
            voting_set_id = int(data.split(":")[2])
            await view_voting_set(update, context, voting_set_id)
        elif data.startswith("voting_sets:edit:"):
            voting_set_id = int(data.split(":")[2])
            await start_voting_set_edit(update, context, voting_set_id)
        elif data.startswith("voting_sets:delete:"):
            voting_set_id = int(data.split(":")[2])
            await delete_voting_set(update, context, voting_set_id)
        elif data == "voting_sets:back":
            await list_voting_sets(update, context)
        else:
            await query.answer("❌ Invalid callback data")

    except Exception as e:
        logger.error(f"Error in voting sets callback handler: {e}")
        await query.answer("❌ An error occurred")


async def list_voting_sets(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """List all voting sets."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            voting_sets = db.query(VotingSet).order_by(VotingSet.created_at.desc()).all()

        if not voting_sets:
            text = (
                "🗳️ **Voting Sets**\n\n"
                "No voting sets found. Create your first voting set to get started."
            )
            keyboard = [
                [InlineKeyboardButton("➕ Create Voting Set", callback_data="voting_sets:create")],
                [InlineKeyboardButton("🔙 Back to Admin", callback_data="admin:back")]
            ]
        else:
            text = "🗳️ **Voting Sets**\n\nSelect a voting set to manage:"
            
            # Use professional keyboard factory for better layout
            from services.keyboards_factory import get_keyboard_factory
            voting_set_data = [
                {
                    'id': voting_set.id,
                    'name': f"{voting_set.name} ({len(voting_set.get_buttons())} buttons)"
                }
                for voting_set in voting_sets
            ]
            keyboard = get_keyboard_factory().create_voting_set_keyboard(voting_set_data)

        reply_kb = keyboard if isinstance(keyboard, InlineKeyboardMarkup) else InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=reply_kb
        )

    except Exception as e:
        logger.error(f"Error in list voting sets: {e}")
        await query.answer("❌ An error occurred")


async def start_voting_set_creation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Start the voting set creation process."""
    try:
        query = update.callback_query

        text = (
            "🗳️ **Create Voting Set**\n\n"
            "Let's create a new voting set. First, send me the name for this voting set.\n\n"
            "**Example names:**\n"
            "• Yes/No\n"
            "• Agree/Disagree/Neutral\n"
            "• Option A/B/C\n"
            "• Rating 1-5\n\n"
            "**Rules:**\n"
            "• Name must be unique\n"
            "• Maximum 50 characters\n"
            "• Use /cancel to abort creation"
        )

        keyboard = [[InlineKeyboardButton("❌ Cancel", callback_data="voting_sets:back")]]

        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

        return SETTING_VOTING_SET_NAME

    except Exception as e:
        logger.error(f"Error in start voting set creation: {e}")
        await query.answer("❌ An error occurred")


async def voting_set_creation_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle messages during voting set creation."""
    try:
        message = update.message
        current_state = context.user_data.get('voting_set_state', SETTING_VOTING_SET_NAME)

        if current_state == SETTING_VOTING_SET_NAME:
            return await handle_voting_set_name(update, context)
        elif current_state == SETTING_VOTING_SET_BUTTONS:
            return await handle_voting_set_buttons(update, context)
        else:
            await message.reply_text("❌ Invalid state. Please start over.")
            return ConversationHandler.END

    except Exception as e:
        logger.error(f"Error in voting set creation message handler: {e}")
        await update.message.reply_text("❌ An error occurred. Please try again.")
        return ConversationHandler.END


async def handle_voting_set_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle voting set name input."""
    try:
        message = update.message
        name = message.text.strip()

        if not name:
            await message.reply_text("❌ Name cannot be empty. Please try again.")
            return SETTING_VOTING_SET_NAME

        if len(name) > 50:
            await message.reply_text("❌ Name too long. Maximum 50 characters allowed.")
            return SETTING_VOTING_SET_NAME

        # Check if name already exists
        with get_db_session() as db:
            existing = db.query(VotingSet).filter(VotingSet.name == name).first()
            if existing:
                await message.reply_text("❌ A voting set with this name already exists. Please choose a different name.")
                return SETTING_VOTING_SET_NAME

        # Check if we're editing or creating
        if 'editing_voting_set' in context.user_data:
            # We're editing - update the existing voting set
            editing_data = context.user_data['editing_voting_set']
            editing_data['name'] = name
            context.user_data['voting_set_state'] = SETTING_VOTING_SET_BUTTONS
        else:
            # We're creating - store name and move to buttons
            context.user_data['voting_set_data'] = {'name': name}
            context.user_data['voting_set_state'] = SETTING_VOTING_SET_BUTTONS

        text = (
            f"✅ **Name set to: {name}**\n\n"
            "Now send me the voting button labels, one per line.\n\n"
            "**Examples:**\n"
            "• Yes\n"
            "• No\n\n"
            "• Agree\n"
            "• Disagree\n"
            "• Neutral\n\n"
            "**Rules:**\n"
            "• Minimum 2 buttons\n"
            "• Maximum 20 buttons\n"
            "• One button per line\n"
            "• Use /cancel to abort creation"
        )

        keyboard = [[InlineKeyboardButton("❌ Cancel", callback_data="voting_sets:back")]]

        await message.reply_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

        return SETTING_VOTING_SET_BUTTONS

    except Exception as e:
        logger.error(f"Error handling voting set name: {e}")
        await message.reply_text("❌ An error occurred. Please try again.")
        return ConversationHandler.END





async def handle_voting_set_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle voting set buttons input."""
    try:
        message = update.message
        button_text = message.text.strip()

        if not button_text:
            await message.reply_text("❌ Please provide button labels separated by commas.")
            return SETTING_VOTING_SET_BUTTONS

        # Parse button labels (one per line)
        buttons = [btn.strip() for btn in button_text.split('\n') if btn.strip()]

        if len(buttons) < 2:
            await message.reply_text("❌ Minimum 2 buttons required. Please try again.")
            return SETTING_VOTING_SET_BUTTONS

        if len(buttons) > 20:
            await message.reply_text("❌ Maximum 20 buttons allowed. Please try again.")
            return SETTING_VOTING_SET_BUTTONS

        # Check if we're editing or creating
        if 'editing_voting_set' in context.user_data:
            # We're editing - update the existing voting set
            editing_data = context.user_data['editing_voting_set']
            editing_data['buttons'] = buttons
            
            success = await update_voting_set_from_data(update, context, editing_data)
            
            if success:
                # Clear stored data
                if 'editing_voting_set' in context.user_data:
                    del context.user_data['editing_voting_set']
                if 'voting_set_state' in context.user_data:
                    del context.user_data['voting_set_state']
                
                kb = [
                    [InlineKeyboardButton("🔙 Back to Voting Sets", callback_data="voting_sets:list")],
                    [InlineKeyboardButton("📝 Create Post", callback_data="admin:create_post")]
                ]
                await message.reply_text(
                    "✅ **Voting Set Updated Successfully!**\n\n"
                    f"**Name:** {editing_data['name']}\n"
                    f"**Buttons:** {', '.join(buttons)}\n\n"
                    "The voting set has been updated.",
                    parse_mode='Markdown',
                    reply_markup=InlineKeyboardMarkup(kb)
                )
                
                return ConversationHandler.END
            else:
                await message.reply_text("❌ Failed to update voting set. Please try again.")
                return SETTING_VOTING_SET_BUTTONS
        else:
            # We're creating - store buttons and create voting set
            voting_set_data = context.user_data.get('voting_set_data', {})
            voting_set_data['buttons'] = buttons

            # Create the voting set
            success = await create_voting_set_from_data(update, context, voting_set_data)

            if success:
                # Clear stored data
                if 'voting_set_data' in context.user_data:
                    del context.user_data['voting_set_data']
                if 'voting_set_state' in context.user_data:
                    del context.user_data['voting_set_state']

                kb = [
                    [InlineKeyboardButton("🔙 Back to Voting Sets", callback_data="voting_sets:list")],
                    [InlineKeyboardButton("📝 Create Post", callback_data="admin:create_post")]
                ]
                await message.reply_text(
                    "✅ **Voting Set Created Successfully!**\n\n"
                    f"**Name:** {voting_set_data['name']}\n"
                    f"**Buttons:** {', '.join(buttons)}\n\n"
                    "You can now use this voting set when creating posts.",
                    parse_mode='Markdown',
                    reply_markup=InlineKeyboardMarkup(kb)
                )

                return ConversationHandler.END
            else:
                await message.reply_text("❌ Failed to create voting set. Please try again.")
                return SETTING_VOTING_SET_BUTTONS

    except Exception as e:
        logger.error(f"Error handling voting set buttons: {e}")
        await message.reply_text("❌ An error occurred. Please try again.")
        return ConversationHandler.END


async def create_voting_set_from_data(update: Update, context: ContextTypes.DEFAULT_TYPE, voting_set_data: dict) -> bool:
    """Create a voting set from stored data."""
    try:
        with get_db_session() as db:
            # Get user ID
            user = update.effective_user
            db_user = db.query(User).filter(User.telegram_id == user.id).first()
            if not db_user:
                logger.error(f"User {user.id} not found in database")
                return False

            # Create voting set
            voting_set = VotingSet(
                name=voting_set_data['name'],
                buttons=json.dumps(voting_set_data['buttons']),
                created_by=db_user.id,
                created_at=datetime.now(),
                updated_at=datetime.now()
            )

            db.add(voting_set)
            db.commit()

            logger.info(f"Created voting set: {voting_set_data['name']} with {len(voting_set_data['buttons'])} buttons")
            return True

    except Exception as e:
        logger.error(f"Error creating voting set: {e}")
        return False


async def update_voting_set_from_data(update: Update, context: ContextTypes.DEFAULT_TYPE, editing_data: dict) -> bool:
    """Update an existing voting set from stored data."""
    try:
        with get_db_session() as db:
            # Get the existing voting set
            voting_set = db.query(VotingSet).filter(VotingSet.id == editing_data['id']).first()
            if not voting_set:
                logger.error(f"Voting set {editing_data['id']} not found for update")
                return False

            # Update the voting set
            voting_set.name = editing_data['name']
            voting_set.buttons = json.dumps(editing_data['buttons'])
            voting_set.updated_at = datetime.now()

            db.commit()

            logger.info(f"Updated voting set: {editing_data['name']} with {len(editing_data['buttons'])} buttons")
            return True

    except Exception as e:
        logger.error(f"Error updating voting set: {e}")
        return False


async def view_voting_set(update: Update, context: ContextTypes.DEFAULT_TYPE, voting_set_id: int) -> None:
    """View details of a specific voting set."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            voting_set = db.query(VotingSet).filter(VotingSet.id == voting_set_id).first()
            if not voting_set:
                await query.answer("❌ Voting set not found")
                return

            # Get usage count
            usage_count = db.query(Post).filter(Post.voting_set_id == voting_set_id).count()

            buttons = voting_set.get_buttons()
            text = (
                f"🗳️ **Voting Set: {voting_set.name}**\n\n"
                f"**Buttons:** {', '.join(buttons)}\n"
                f"**Button Count:** {len(buttons)}\n"
                f"**Usage Count:** {usage_count} posts\n"
                f"**Created:** {voting_set.created_at.strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"**Updated:** {voting_set.updated_at.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
                "**Actions:**"
            )

            keyboard = [
                [InlineKeyboardButton("✏️ Edit Set", callback_data=f"voting_sets:edit:{voting_set_id}")],
                [InlineKeyboardButton("🗑️ Delete Set", callback_data=f"voting_sets:delete:{voting_set_id}")],
                [InlineKeyboardButton("🔙 Back to List", callback_data="voting_sets:list")]
            ]

            await query.edit_message_text(
                text,
                parse_mode='Markdown',
                reply_markup=InlineKeyboardMarkup(keyboard)
            )

    except Exception as e:
        logger.error(f"Error viewing voting set: {e}")
        await query.answer("❌ An error occurred")


async def delete_voting_set(update: Update, context: ContextTypes.DEFAULT_TYPE, voting_set_id: int) -> None:
    """Delete a voting set."""
    try:
        query = update.callback_query

        with get_db_session() as db:
            voting_set = db.query(VotingSet).filter(VotingSet.id == voting_set_id).first()
            if not voting_set:
                await query.answer("❌ Voting set not found")
                return

            # Disassociate from posts if used, then delete anyway per request
            usage_count = db.query(Post).filter(Post.voting_set_id == voting_set_id).count()
            if usage_count > 0:
                # Set voting_set_id to NULL for all posts referencing this set
                db.query(Post).filter(Post.voting_set_id == voting_set_id).update({Post.voting_set_id: None})

            # Delete the voting set
            db.delete(voting_set)
            db.commit()

            await query.answer("✅ Voting set deleted successfully")
            logger.info(f"Deleted voting set: {voting_set.name} (detached from {usage_count} posts)")

            # Go back to list
            await list_voting_sets(update, context)

    except Exception as e:
        logger.error(f"Error deleting voting set: {e}")
        await query.answer("❌ An error occurred")


async def start_voting_set_edit(update: Update, context: ContextTypes.DEFAULT_TYPE, voting_set_id: int = None) -> int:
    """Start editing an existing voting set."""
    try:
        query = update.callback_query
        if voting_set_id is None:
            voting_set_id = int(query.data.split(":")[2])
        
        with get_db_session() as db:
            voting_set = db.query(VotingSet).filter(VotingSet.id == voting_set_id).first()
            if not voting_set:
                await query.answer("❌ Voting set not found")
                return ConversationHandler.END
        
        # Store editing data
        context.user_data['editing_voting_set'] = {
            'id': voting_set_id,
            'name': voting_set.name,
            'buttons': voting_set.get_buttons()
        }
        context.user_data['voting_set_state'] = SETTING_VOTING_SET_NAME
        
        text = (
            f"✏️ **Editing Voting Set: {voting_set.name}**\n\n"
            f"Send me the new name for this voting set.\n\n"
            f"**Current name:** {voting_set.name}\n"
            f"**Current buttons:** {', '.join(voting_set.get_buttons())}\n\n"
            "**Rules:**\n"
            "• Name must be unique\n"
            "• Maximum 50 characters\n"
            "• Use /cancel to abort editing"
        )
        
        keyboard = [[InlineKeyboardButton("❌ Cancel", callback_data="voting_sets:back")]]
        
        await query.edit_message_text(
            text,
            parse_mode='Markdown',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        return SETTING_VOTING_SET_NAME
        
    except Exception as e:
        logger.error(f"Error starting voting set edit: {e}")
        await query.answer("❌ An error occurred")
        return ConversationHandler.END





async def cancel_voting_set_creation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancel voting set creation."""
    try:
        # Clear stored data
        if 'voting_set_data' in context.user_data:
            del context.user_data['voting_set_data']
        if 'editing_voting_set' in context.user_data:
            del context.user_data['editing_voting_set']
        if 'voting_set_state' in context.user_data:
            del context.user_data['voting_set_state']

        await _reply_text(
            update, context,
            "❌ **Voting Set Creation Cancelled**\n\nUse /admin to access the admin panel.",
            parse_mode='Markdown'
        )

        return ConversationHandler.END

    except Exception as e:
        logger.error(f"Error cancelling voting set creation: {e}")
        return ConversationHandler.END
