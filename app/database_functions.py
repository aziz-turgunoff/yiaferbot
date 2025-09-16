"""
Database functions for the Telegram Voting Bot.
Provides high-level database operations for voting functionality.
"""

import logging
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone

try:
    from .db import get_db_session
    from .models import User, Post, Vote, VoteButton, Channel, Settings, VotingSet
except ImportError:
    from db import get_db_session
    from models import User, Post, Vote, VoteButton, Channel, Settings, VotingSet

logger = logging.getLogger(__name__)


async def has_user_voted(user_id: int) -> bool:
    """Check if a user has already voted."""
    try:
        with get_db_session() as db:
            # Check if user exists
            user = db.query(User).filter(User.telegram_id == user_id).first()
            if not user:
                return False
            
            # Check if user has any active votes
            existing_vote = db.query(Vote).filter(
                Vote.user_id == user.id,
                Vote.revoked == False
            ).first()
            
            return existing_vote is not None
            
    except Exception as e:
        logger.error(f"Error checking if user {user_id} has voted: {e}")
        return False


async def record_vote(user_id: int, option_name: str) -> bool:
    """Record a vote for a user by option name."""
    try:
        with get_db_session() as db:
            # Get user record
            user = db.query(User).filter(User.telegram_id == user_id).first()
            if not user:
                logger.error(f"User {user_id} not found")
                return False
            
            # Find voting option by name
            option = db.query(VoteButton).filter(VoteButton.label == option_name).first()
            if not option:
                logger.error(f"Voting option '{option_name}' not found")
                return False
            
            # Check if user already voted on this post
            existing_vote = db.query(Vote).filter(
                Vote.user_id == user.id,
                Vote.post_id == option.post_id,
                Vote.revoked == False
            ).first()
            
            if existing_vote:
                logger.warning(f"User {user_id} already voted on post {option.post_id}")
                return False
            
            # Create new vote
            vote = Vote(
                user_id=user.id,
                post_id=option.post_id,
                vote_button_id=option.id,
                created_at=datetime.now(timezone.utc),
                revoked=False
            )
            db.add(vote)
            
            # Update button vote count
            option.total_votes += 1
            
            db.commit()
            logger.info(f"Vote recorded: User {user_id} voted for option '{option_name}'")
            return True
            
    except Exception as e:
        logger.error(f"Error recording vote: {e}")
        return False


async def record_vote_by_id(user_id: int, option_id: int) -> bool:
    """Record a vote for a user by option ID."""
    try:
        with get_db_session() as db:
            # Get user record
            user = db.query(User).filter(User.telegram_id == user_id).first()
            if not user:
                logger.error(f"User {user_id} not found")
                return False
            
            # Get voting option
            option = db.query(VoteButton).filter(VoteButton.id == option_id).first()
            if not option:
                logger.error(f"Voting option {option_id} not found")
                return False
            
            # Check if user already voted on this post
            existing_vote = db.query(Vote).filter(
                Vote.user_id == user.id,
                Vote.post_id == option.post_id,
                Vote.revoked == False
            ).first()
            
            if existing_vote:
                logger.warning(f"User {user_id} already voted on post {option.post_id}")
                return False
            
            # Create new vote
            vote = Vote(
                user_id=user.id,
                post_id=option.post_id,
                vote_button_id=option_id,
                created_at=datetime.now(timezone.utc),
                revoked=False
            )
            db.add(vote)
            
            # Update button vote count
            option.total_votes += 1
            
            db.commit()
            logger.info(f"Vote recorded: User {user_id} voted for option {option_id}")
            return True
            
    except Exception as e:
        logger.error(f"Error recording vote: {e}")
        return False


async def get_vote_counts() -> Dict[str, int]:
    """Get vote counts for all options."""
    try:
        with get_db_session() as db:
            buttons = db.query(VoteButton).all()
            counts = {}
            
            for button in buttons:
                vote_count = db.query(Vote).filter(
                    Vote.vote_button_id == button.id,
                    Vote.revoked == False
                ).count()
                
                counts[button.label] = vote_count
            
            return counts
            
    except Exception as e:
        logger.error(f"Error getting vote counts: {e}")
        return {}


async def is_voting_active() -> bool:
    """Check if voting is currently active."""
    try:
        # For now, assume voting is always active
        # This can be extended to check specific settings or time windows
        return True
        
    except Exception as e:
        logger.error(f"Error checking if voting is active: {e}")
        return False


async def get_voting_options() -> List[Dict[str, Any]]:
    """Get all available voting options."""
    try:
        with get_db_session() as db:
            buttons = db.query(VoteButton).all()
            options = []
            
            for button in buttons:
                options.append({
                    'id': button.id,
                    'label': button.label,
                    'post_id': button.post_id,
                    'total_votes': button.total_votes
                })
            
            return options
            
    except Exception as e:
        logger.error(f"Error getting voting options: {e}")
        return []


async def get_voting_options_with_counts() -> List[Dict[str, Any]]:
    """Get voting options with their current vote counts."""
    try:
        with get_db_session() as db:
            buttons = db.query(VoteButton).all()
            options = []
            
            for button in buttons:
                vote_count = db.query(Vote).filter(
                    Vote.vote_button_id == button.id,
                    Vote.revoked == False
                ).count()
                
                options.append({
                    'id': button.id,
                    'label': button.label,
                    'post_id': button.post_id,
                    'total_votes': vote_count
                })
            
            return options
            
    except Exception as e:
        logger.error(f"Error getting voting options with counts: {e}")
        return []


async def get_target_post_id() -> Optional[int]:
    """Get the target post ID for voting."""
    try:
        # This function can be extended to get the current active post
        # For now, return None
        return None
        
    except Exception as e:
        logger.error(f"Error getting target post ID: {e}")
        return None


async def get_user_by_telegram_id(telegram_id: int) -> Optional[Dict[str, Any]]:
    """Get user by Telegram ID."""
    try:
        with get_db_session() as db:
            user = db.query(User).filter(User.telegram_id == telegram_id).first()
            if user:
                return {
                    'id': user.id,
                    'telegram_id': user.telegram_id,
                    'username': user.username,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'role': user.role,
                    'is_verified': getattr(user, 'is_verified', False)
                }
            return None
            
    except Exception as e:
        logger.error(f"Error getting user {telegram_id}: {e}")
        return None


async def update_user_subscription(telegram_id: int, is_subscribed: bool) -> bool:
    """Update user subscription status."""
    try:
        with get_db_session() as db:
            user = db.query(User).filter(User.telegram_id == telegram_id).first()
            if user:
                # Update subscription status if the field exists
                if hasattr(user, 'is_subscribed'):
                    user.is_subscribed = is_subscribed
                
                db.commit()
                logger.info(f"Updated subscription status for user {telegram_id}: {is_subscribed}")
                return True
            return False
            
    except Exception as e:
        logger.error(f"Error updating subscription for user {telegram_id}: {e}")
        return False


async def get_default_channel_chat_id() -> Optional[int]:
    """Get the default channel chat ID."""
    try:
        with get_db_session() as db:
            # Get the first active channel
            channel = db.query(Channel).filter(Channel.is_active == True).first()
            if channel:
                return channel.telegram_chat_id
            return None
            
    except Exception as e:
        logger.error(f"Error getting default channel chat ID: {e}")
        return None

async def get_voting_sets() -> List[Dict[str, Any]]:
    """Get all available voting sets."""
    try:
        with get_db_session() as db:
            voting_sets = db.query(VotingSet).filter(VotingSet.id > 0).all()
            return [voting_set.to_dict() for voting_set in voting_sets]
    except Exception as e:
        logger.error(f"Error getting voting sets: {e}")
        return []

async def get_voting_set_options(voting_set_id: int) -> List[Dict[str, Any]]:
    """Get voting options for a specific voting set."""
    try:
        with get_db_session() as db:
            voting_set = db.query(VotingSet).filter(VotingSet.id == voting_set_id).first()
            if not voting_set:
                return []
            
            # Get buttons as list
            buttons = voting_set.get_buttons()
            
            # Convert to option format
            options = []
            for i, button_name in enumerate(buttons):
                options.append({
                    'id': i + 1,  # Use index as ID
                    'name': button_name
                })
            
            return options
    except Exception as e:
        logger.error(f"Error getting voting set options: {e}")
        return []

async def get_default_voting_set_id() -> Optional[int]:
    """Get the default voting set ID."""
    try:
        with get_db_session() as db:
            # Get the first available voting set
            voting_set = db.query(VotingSet).first()
            return voting_set.id if voting_set else None
    except Exception as e:
        logger.error(f"Error getting default voting set: {e}")
        return None

async def store_post_in_database(message_id: int, channel_id: str, 
                                voting_set_id: Optional[int] = None) -> Optional[int]:
    """Store post information in database."""
    try:
        with get_db_session() as db:
            # Check if post already exists
            existing_post = db.query(Post).filter(
                Post.message_id == message_id,
                Post.channel_id == channel_id
            ).first()
            
            if existing_post:
                # Update existing post
                existing_post.voting_set_id = voting_set_id
                existing_post.updated_at = datetime.now(timezone.utc)
                db.commit()
                return existing_post.id
            
            # Create new post
            post = Post(
                message_id=message_id,
                channel_id=channel_id,
                voting_set_id=voting_set_id,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
            db.add(post)
            db.commit()
            
            return post.id
    except Exception as e:
        logger.error(f"Error storing post in database: {e}")
        return None

async def is_managed_channel(channel_id: str) -> bool:
    """Check if channel is managed by the bot."""
    try:
        with get_db_session() as db:
            channel = db.query(Channel).filter(
                Channel.telegram_chat_id == int(channel_id),
                Channel.is_active == True
            ).first()
            return channel is not None
    except Exception as e:
        logger.error(f"Error checking if channel is managed: {e}")
        return False

async def get_vote_counts() -> List[Dict[str, Any]]:
    """Get vote counts for all voting options."""
    try:
        with get_db_session() as db:
            # Get all vote buttons with their vote counts
            vote_counts = db.query(
                VoteButton.label,
                VoteButton.total_votes
            ).all()
            
            return [
                {
                    'name': button.label,
                    'votes_count': button.total_votes
                }
                for button in vote_counts
            ]
    except Exception as e:
        logger.error(f"Error getting vote counts: {e}")
        return []
