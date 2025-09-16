"""
SQLAlchemy models for the Telegram Voting Bot.
"""
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from enum import Enum as PyEnum
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, 
    ForeignKey, BigInteger, Index, UniqueConstraint, CheckConstraint
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, Mapped, validates
from sqlalchemy.dialects.sqlite import INTEGER
import logging

Base = declarative_base()
logger = logging.getLogger(__name__)


class UserRole(PyEnum):
    """User role enumeration."""
    USER = "user"
    ADMIN = "admin"
    SUPERADMIN = "superadmin"


class User(Base):
    """
    User model representing Telegram users.
    """
    __tablename__ = "users"
    
    id: Mapped[int] = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = Column(BigInteger, unique=True, nullable=False, index=True)
    username: Mapped[Optional[str]] = Column(String(255), nullable=True)
    first_name: Mapped[str] = Column(String(255), nullable=False)
    last_name: Mapped[Optional[str]] = Column(String(255), nullable=True)
    role: Mapped[str] = Column(String(20), nullable=False, default=UserRole.USER.value, index=True)
    created_at: Mapped[datetime] = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    
    # Relationships
    posts: Mapped[List["Post"]] = relationship("Post", back_populates="created_by_user", cascade="all, delete-orphan")
    votes: Mapped[List["Vote"]] = relationship("Vote", back_populates="user", foreign_keys="[Vote.user_id]", cascade="all, delete-orphan")
    created_settings: Mapped[List["Settings"]] = relationship("Settings", back_populates="creator", cascade="all, delete-orphan")
    voting_sets: Mapped[List["VotingSet"]] = relationship("VotingSet", back_populates="creator", cascade="all, delete-orphan")
    failed_attempts: Mapped[List["FailedAttempt"]] = relationship("FailedAttempt", primaryjoin="User.telegram_id == foreign(FailedAttempt.telegram_id)", cascade="all, delete-orphan")
    
    # Indexes for performance
    __table_args__ = (
        Index('idx_users_telegram_id', 'telegram_id'),
        Index('idx_users_role', 'role'),
        Index('idx_users_created_at', 'created_at'),
    )
    
    @validates('role')
    def validate_role(self, key, value):
        """Validate user role."""
        if value not in [role.value for role in UserRole]:
            raise ValueError(f"Invalid role: {value}")
        return value
    
    def is_admin(self) -> bool:
        """Check if user is admin or superadmin."""
        return self.role in [UserRole.ADMIN.value, UserRole.SUPERADMIN.value]
    
    def is_superadmin(self) -> bool:
        """Check if user is superadmin."""
        return self.role == UserRole.SUPERADMIN.value


class Channel(Base):
    """
    Channel model representing Telegram channels where posts are published.
    """
    __tablename__ = "channels"
    
    id: Mapped[int] = Column(Integer, primary_key=True, autoincrement=True)
    telegram_chat_id: Mapped[int] = Column(BigInteger, unique=True, nullable=False, index=True)
    title: Mapped[str] = Column(String(255), nullable=False)
    username: Mapped[Optional[str]] = Column(String(255), nullable=True)
    is_active: Mapped[bool] = Column(Boolean, default=True, nullable=False)
    # Channel purpose flags
    for_post_creation: Mapped[bool] = Column(Boolean, default=True, nullable=False, index=True)
    for_subscription: Mapped[bool] = Column(Boolean, default=True, nullable=False, index=True)
    created_by: Mapped[Optional[int]] = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    
    # Relationships
    posts: Mapped[List["Post"]] = relationship("Post", back_populates="channel", cascade="all, delete-orphan")
    settings: Mapped[List["Settings"]] = relationship("Settings", back_populates="channel", cascade="all, delete-orphan")
    creator: Mapped[Optional["User"]] = relationship("User", foreign_keys=[created_by])
    
    # Indexes for performance
    __table_args__ = (
        Index('idx_channels_telegram_chat_id', 'telegram_chat_id'),
        Index('idx_channels_is_active', 'is_active'),
        Index('idx_channels_for_post_creation', 'for_post_creation'),
        Index('idx_channels_for_subscription', 'for_subscription'),
        Index('idx_channels_created_by', 'created_by'),
        Index('idx_channels_created_at', 'created_at'),
    )


class Post(Base):
    """
    Post model representing messages published in channels.
    """
    __tablename__ = "posts"
    
    id: Mapped[int] = Column(Integer, primary_key=True, autoincrement=True)
    channel_id: Mapped[int] = Column(Integer, ForeignKey("channels.id"), nullable=False, index=True)
    chat_message_id: Mapped[Optional[int]] = Column(BigInteger, nullable=True, index=True)
    title: Mapped[str] = Column(String(500), nullable=False)
    content: Mapped[str] = Column(Text, nullable=False)
    parse_mode: Mapped[str] = Column(String(20), default="HTML", nullable=False)
    disable_web_preview: Mapped[bool] = Column(Boolean, default=False, nullable=False)
    disable_notification: Mapped[bool] = Column(Boolean, default=False, nullable=False)
    is_sent: Mapped[bool] = Column(Boolean, default=False, nullable=False, index=True)
    sent_at: Mapped[Optional[datetime]] = Column(DateTime, nullable=True)
    voting_allowed: Mapped[bool] = Column(Boolean, default=True, nullable=False)
    allow_vote_changes: Mapped[bool] = Column(Boolean, default=False, nullable=False)
    voting_set_id: Mapped[Optional[int]] = Column(Integer, ForeignKey("voting_sets.id"), nullable=True, index=True)
    created_by: Mapped[int] = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    channel: Mapped["Channel"] = relationship("Channel", back_populates="posts")
    created_by_user: Mapped["User"] = relationship("User", back_populates="posts")
    voting_set: Mapped[Optional["VotingSet"]] = relationship("VotingSet", foreign_keys=[voting_set_id])
    vote_buttons: Mapped[List["VoteButton"]] = relationship("VoteButton", back_populates="post", cascade="all, delete-orphan")
    votes: Mapped[List["Vote"]] = relationship("Vote", back_populates="post", cascade="all, delete-orphan")
    pending_votes: Mapped[List["PendingVote"]] = relationship("PendingVote", back_populates="post", cascade="all, delete-orphan")
    
    # Indexes for performance
    __table_args__ = (
        Index('idx_posts_channel_id', 'channel_id'),
        Index('idx_posts_is_sent', 'is_sent'),
        Index('idx_posts_created_by', 'created_by'),
        Index('idx_posts_created_at', 'created_at'),
        Index('idx_posts_voting_allowed', 'voting_allowed'),
        Index('idx_posts_voting_set_id', 'voting_set_id'),
    )
    
    @validates('parse_mode')
    def validate_parse_mode(self, key, value):
        """Validate parse mode."""
        valid_modes = ["HTML", "Markdown", "MarkdownV2"]
        if value not in valid_modes:
            raise ValueError(f"Invalid parse mode: {value}")
        return value


class VoteButton(Base):
    """
    VoteButton model representing voting options for posts.
    """
    __tablename__ = "vote_buttons"
    
    id: Mapped[int] = Column(Integer, primary_key=True, autoincrement=True)
    post_id: Mapped[int] = Column(Integer, ForeignKey("posts.id"), nullable=False, index=True)
    label: Mapped[str] = Column(String(255), nullable=False)
    callback_key: Mapped[str] = Column(String(100), unique=True, nullable=False, index=True)
    total_votes: Mapped[int] = Column(Integer, default=0, nullable=False)
    
    # Relationships
    post: Mapped["Post"] = relationship("Post", back_populates="vote_buttons")
    votes: Mapped[List["Vote"]] = relationship("Vote", back_populates="vote_button", cascade="all, delete-orphan")
    
    # Indexes and constraints
    __table_args__ = (
        Index('idx_vote_buttons_post_id', 'post_id'),
        Index('idx_vote_buttons_callback_key', 'callback_key'),
        UniqueConstraint('callback_key', name='uq_vote_buttons_callback_key'),
    )
    
    def update_vote_count(self) -> None:
        """Update the cached vote count from actual votes."""
        from sqlalchemy import func
        try:
            from .db import get_db_session
        except ImportError:
            from db import get_db_session
        
        with get_db_session() as db:
            count = db.query(func.count(Vote.id)).filter(
                Vote.vote_button_id == self.id,
                Vote.revoked == False
            ).scalar()
            self.total_votes = count or 0


class Vote(Base):
    """
    Vote model representing individual votes on vote buttons.
    """
    __tablename__ = "votes"
    
    id: Mapped[int] = Column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    post_id: Mapped[int] = Column(Integer, ForeignKey("posts.id"), nullable=False, index=True)
    vote_button_id: Mapped[int] = Column(Integer, ForeignKey("vote_buttons.id"), nullable=False, index=True)
    code: Mapped[str] = Column(String(6), nullable=False, index=True)
    created_at: Mapped[datetime] = Column(DateTime, default=datetime.utcnow, nullable=False)
    revoked: Mapped[bool] = Column(Boolean, default=False, nullable=False, index=True)
    revoked_at: Mapped[Optional[datetime]] = Column(DateTime, nullable=True)
    revoked_by: Mapped[Optional[int]] = Column(Integer, ForeignKey("users.id"), nullable=True)
    previous_vote_id: Mapped[Optional[int]] = Column(Integer, ForeignKey("votes.id"), nullable=True)
    
    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="votes", foreign_keys=[user_id])
    post: Mapped["Post"] = relationship("Post", back_populates="votes")
    vote_button: Mapped["VoteButton"] = relationship("VoteButton", back_populates="votes")
    revoker: Mapped["User"] = relationship("User", foreign_keys=[revoked_by])
    previous_vote: Mapped["Vote"] = relationship("Vote", foreign_keys=[previous_vote_id], remote_side=[id])
    
    # Indexes and constraints
    __table_args__ = (
        Index('idx_votes_user_id', 'user_id'),
        Index('idx_votes_post_id', 'post_id'),
        Index('idx_votes_vote_button_id', 'vote_button_id'),
        Index('idx_votes_code', 'code'),
        Index('idx_votes_revoked', 'revoked'),
        Index('idx_votes_created_at', 'created_at'),
        UniqueConstraint('user_id', 'post_id', name='uq_votes_user_post'),
        CheckConstraint('length(code) = 6', name='ck_votes_code_length'),
    )
    
    @validates('code')
    def validate_code(self, key, value):
        """Validate vote code format."""
        if not value.isdigit() or len(value) != 6:
            raise ValueError("Vote code must be exactly 6 digits")
        return value


class SecuritySettings(Base):
    """
    Security settings model for storing configurable security parameters.
    """
    __tablename__ = "security_settings"
    
    id: Mapped[int] = Column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = Column(String(100), unique=True, nullable=False, index=True)
    value: Mapped[str] = Column(Text, nullable=False)
    description: Mapped[Optional[str]] = Column(Text, nullable=True)
    created_at: Mapped[datetime] = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at: Mapped[datetime] = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)
    
    @classmethod
    def get_value(cls, key: str, default: str = None) -> str:
        """Get a security setting value, with fallback to default."""
        try:
            from .db import get_db_session
            with get_db_session() as db:
                setting = db.query(cls).filter(cls.key == key).first()
                return setting.value if setting else default
        except Exception:
            return default
    
    @classmethod
    def set_value(cls, key: str, value: str, description: str = None) -> None:
        """Set a security setting value."""
        try:
            try:
                from .db import get_db_session
            except ImportError:
                from db import get_db_session
            with get_db_session() as db:
                setting = db.query(cls).filter(cls.key == key).first()
                if setting:
                    setting.value = value
                    setting.description = description
                    setting.updated_at = datetime.now(timezone.utc)
                else:
                    setting = cls(key=key, value=value, description=description)
                    db.add(setting)
                db.commit()
        except Exception as e:
            logger.error(f"Failed to set security setting {key}: {e}")


class FailedAttempt(Base):
    """
    Failed attempt model for tracking suspicious behavior and rate limiting.
    """
    __tablename__ = "failed_attempts"
    
    id: Mapped[int] = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = Column(BigInteger, nullable=False, index=True)
    attempt_type: Mapped[str] = Column(String(50), nullable=False, index=True)
    details: Mapped[Optional[str]] = Column(Text, nullable=True)
    ip_address: Mapped[Optional[str]] = Column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = Column(Text, nullable=True)
    created_at: Mapped[datetime] = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    
    # Relationships
    user: Mapped["User"] = relationship("User", foreign_keys=[telegram_id], primaryjoin="FailedAttempt.telegram_id == User.telegram_id", overlaps="failed_attempts")


class PendingVote(Base):
    """
    Pending vote model for tracking votes that are being processed.
    """
    __tablename__ = "pending_votes"
    
    id: Mapped[int] = Column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    post_id: Mapped[int] = Column(Integer, ForeignKey("posts.id"), nullable=False, index=True)
    vote_button_id: Mapped[int] = Column(Integer, ForeignKey("vote_buttons.id"), nullable=False, index=True)
    code: Mapped[str] = Column(String(6), nullable=False, unique=True, index=True)
    created_at: Mapped[datetime] = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    expires_at: Mapped[datetime] = Column(DateTime, nullable=False, index=True)
    
    # Relationships
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    post: Mapped["Post"] = relationship("Post", foreign_keys=[post_id])
    vote_button: Mapped["VoteButton"] = relationship("VoteButton", foreign_keys=[vote_button_id])
    
    def is_expired(self) -> bool:
        """Check if this pending vote has expired."""
        return datetime.now(timezone.utc) > self.expires_at


class Settings(Base):
    """
    Settings model for storing global and channel-specific configuration.
    """
    __tablename__ = "settings"
    
    id: Mapped[int] = Column(Integer, primary_key=True, autoincrement=True)
    channel_id: Mapped[Optional[int]] = Column(Integer, ForeignKey("channels.id"), nullable=True, index=True)
    
    # Post formatting settings
    parse_mode: Mapped[str] = Column(String(20), default="HTML", nullable=False)
    disable_web_page_preview: Mapped[bool] = Column(Boolean, default=False, nullable=False)
    disable_notification: Mapped[bool] = Column(Boolean, default=False, nullable=False)
    
    # Default voting settings
    default_voting_allowed: Mapped[bool] = Column(Boolean, default=True, nullable=False)
    default_allow_vote_changes: Mapped[bool] = Column(Boolean, default=False, nullable=False)
    
    # Default voting buttons (JSON array of strings)
    default_voting_buttons: Mapped[str] = Column(Text, default='["Yes", "No"]', nullable=False)
    
    # Metadata
    created_by: Mapped[int] = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at: Mapped[datetime] = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)
    
    # Relationships
    channel: Mapped[Optional["Channel"]] = relationship("Channel", back_populates="settings")
    creator: Mapped["User"] = relationship("User", back_populates="created_settings")
    
    # Constraints
    __table_args__ = (
        CheckConstraint("(channel_id IS NULL) OR (channel_id IS NOT NULL)", name="valid_channel_id"),
        CheckConstraint("parse_mode IN ('HTML', 'Markdown', 'MarkdownV2')", name="valid_parse_mode"),
    )
    
    def get_default_buttons(self) -> List[str]:
        """Get default voting buttons as a list."""
        try:
            import json
            return json.loads(self.default_voting_buttons)
        except (json.JSONDecodeError, TypeError):
            return ["Yes", "No"]
    
    def set_default_buttons(self, buttons: List[str]) -> None:
        """Set default voting buttons from a list."""
        import json
        self.default_voting_buttons = json.dumps(buttons)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert settings to dictionary for easy access."""
        return {
            'parse_mode': self.parse_mode,
            'disable_web_page_preview': self.disable_web_page_preview,
            'disable_notification': self.disable_notification,
            'default_voting_buttons': self.get_default_buttons(),
            'channel_id': self.channel_id,
            'is_global': self.channel_id is None
        }


class VotingSet(Base):
    """
    VotingSet model for storing reusable voting button configurations.
    """
    __tablename__ = "voting_sets"
    
    id: Mapped[int] = Column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = Column(String(255), nullable=False, unique=True)
    
    # Voting buttons stored as JSON array of strings
    buttons: Mapped[str] = Column("buttons_json", Text, nullable=False)
    
    # Metadata
    created_by: Mapped[int] = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at: Mapped[datetime] = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)
    
    # Relationships
    creator: Mapped["User"] = relationship("User", back_populates="voting_sets")
    posts: Mapped[List["Post"]] = relationship("Post", foreign_keys="[Post.voting_set_id]", overlaps="voting_set")
    
    # Constraints
    __table_args__ = (
        UniqueConstraint('name', name='unique_voting_set_name'),
    )
    
    def get_buttons(self) -> List[str]:
        """Get voting buttons as a list."""
        try:
            import json
            return json.loads(self.buttons)
        except (json.JSONDecodeError, TypeError):
            return []
    
    def set_buttons(self, buttons: List[str]) -> None:
        """Set voting buttons from a list."""
        import json
        self.buttons = json.dumps(buttons)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert voting set to dictionary for easy access."""
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'buttons': self.get_buttons(),
            'created_by': self.created_by,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


# Helper functions for vote counting and user voting status
def get_vote_count_for_button(vote_button_id: int) -> int:
    """Get the total vote count for a specific vote button."""
    try:
        from .db import get_db_session
    except ImportError:
        from db import get_db_session
    
    with get_db_session() as db:
        count = db.query(Vote).filter(
            Vote.vote_button_id == vote_button_id,
            Vote.revoked == False
        ).count()
        return count


def has_user_voted_on_post(user_id: int, post_id: int) -> bool:
    """Check if a user has voted on a specific post."""
    try:
        from .db import get_db_session
    except ImportError:
        from db import get_db_session
    
    with get_db_session() as db:
        vote = db.query(Vote).filter(
            Vote.user_id == user_id,
            Vote.post_id == post_id,
            Vote.revoked == False
        ).first()
        return vote is not None


def get_user_vote_on_post(user_id: int, post_id: int) -> Optional[Vote]:
    """Get a user's vote on a specific post."""
    try:
        from .db import get_db_session
    except ImportError:
        from db import get_db_session
    
    with get_db_session() as db:
        vote = db.query(Vote).filter(
            Vote.user_id == user_id,
            Vote.post_id == post_id,
            Vote.revoked == False
        ).first()
        return vote


def get_post_vote_summary(post_id: int) -> dict:
    """Get a summary of votes for a specific post."""
    try:
        from .db import get_db_session
    except ImportError:
        from db import get_db_session
    
    with get_db_session() as db:
        buttons = db.query(VoteButton).filter(VoteButton.post_id == post_id).all()
        summary = {}
        
        for button in buttons:
            # Update cached count
            button.update_vote_count()
            summary[button.label] = button.total_votes
        
        return summary


def generate_vote_code() -> str:
    """Generate a random 6-digit vote code."""
    import random
    return f"{random.randint(100000, 999999)}"


# Database migration helper
def get_migration_notes() -> dict:
    """Get migration notes for database versioning."""
    return {
        "v1.0": [
            "Create initial tables: users, channels, posts, vote_buttons, votes, planned_jobs",
            "Add basic indexes on primary keys and foreign keys"
        ],
        "v1.1": [
            "Add role field to users table with enum values",
            "Add is_active field to channels table",
            "Add voting_allowed field to posts table",
            "Add total_votes field to vote_buttons table",
            "Add revoked field to votes table"
        ],
        "v1.2": [
            "Add performance indexes on frequently queried fields",
            "Add unique constraints on callback_key and user_id+post_id",
            "Add check constraints for data validation"
        ],
        "v1.3": [
            "Add index on is_sent for post queries",
            "Optimize vote counting queries with cached total_votes"
        ],
        "v1.4": [
            "Add settings table for global and channel-specific configuration",
            "Add parse_mode, disable_notification, disable_web_page_preview, default_voting_buttons fields"
        ],
        "v1.5": [
            "Add security_settings table for configurable security parameters",
            "Add failed_attempts table for tracking suspicious behavior",
            "Add pending_votes table for temporary vote storage with TTL",
            "Enhanced votes table with revocation support and unique constraints",
            "Add allow_vote_changes field to posts"
        ],
        "v1.6": [
            "Add voting_sets table for reusable voting button configurations",
            "Add name, description, buttons, created_by, created_at, updated_at fields",
            "Add voting_set_id field to posts for linking posts to voting sets"
        ],
        "v1.7": [
            "Add channel purpose flags: for_post_creation and for_subscription",
            "Add created_by field to channels table",
            "Add indexes for new channel fields"
        ]
    }
