"""
Database manager for the Telegram Voting Bot.
Provides high-level database operations for voting functionality.
"""

import logging
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone

try:
    from ..db import get_db_session
    from ..models import User, Post, Vote, VoteButton, Channel, PendingVote
except ImportError:
    from db import get_db_session
    from models import User, Post, Vote, VoteButton, Channel, PendingVote

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Database manager for voting operations."""
    
    @staticmethod
    async def get_post_by_id(post_id: int) -> Optional[Dict[str, Any]]:
        """Get post by ID."""
        try:
            with get_db_session() as db:
                post = db.query(Post).filter(Post.id == post_id).first()
                if post:
                    return {
                        'id': post.id,
                        'title': post.title,
                        'channel_id': post.channel_id,
                        'voting_allowed': post.voting_allowed,
                        'allow_vote_changes': post.allow_vote_changes,
                        'chat_message_id': post.chat_message_id
                    }
                return None
        except Exception as e:
            logger.error(f"Error getting post {post_id}: {e}")
            return None
    
    @staticmethod
    async def get_voting_button_by_id(button_id: int) -> Optional[Dict[str, Any]]:
        """Get voting button by ID."""
        try:
            with get_db_session() as db:
                button = db.query(VoteButton).filter(VoteButton.id == button_id).first()
                if button:
                    return {
                        'id': button.id,
                        'label': button.label,
                        'post_id': button.post_id
                    }
                return None
        except Exception as e:
            logger.error(f"Error getting button {button_id}: {e}")
            return None
    
    @staticmethod
    async def get_channel_by_id(channel_id: int) -> Optional[Dict[str, Any]]:
        """Get channel by ID."""
        try:
            with get_db_session() as db:
                channel = db.query(Channel).filter(Channel.id == channel_id).first()
                if channel:
                    return {
                        'id': channel.id,
                        'title': channel.title,
                        'username': getattr(channel, 'username', None),
                        'telegram_chat_id': channel.telegram_chat_id
                    }
                return None
        except Exception as e:
            logger.error(f"Error getting channel {channel_id}: {e}")
            return None
    
    @staticmethod
    async def get_voting_option_by_id(option_id: int) -> Optional[Dict[str, Any]]:
        """Get voting option by ID."""
        try:
            with get_db_session() as db:
                option = db.query(VoteButton).filter(VoteButton.id == option_id).first()
                if option:
                    return {
                        'id': option.id,
                        'name': option.label,
                        'post_id': option.post_id
                    }
                return None
        except Exception as e:
            logger.error(f"Error getting option {option_id}: {e}")
            return None
    
    @staticmethod
    async def record_vote(user_id: int, option_id: int, source_message_id: Optional[int] = None) -> bool:
        """Record a vote for a user."""
        try:
            with get_db_session() as db:
                # Get user record
                user = db.query(User).filter(User.telegram_id == user_id).first()
                if not user:
                    logger.error(f"User {user_id} not found")
                    return False
                
                # Get option
                option = db.query(VoteButton).filter(VoteButton.id == option_id).first()
                if not option:
                    logger.error(f"Option {option_id} not found")
                    return False
                
                # Check if user already voted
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


# Create global instance
db_manager = DatabaseManager()
