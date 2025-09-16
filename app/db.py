"""
Database session management and initialization for the Telegram Voting Bot.
"""
import logging
from typing import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import SQLAlchemyError
from contextlib import contextmanager

try:
    from .models import Base, SecuritySettings
    from .settings import DATABASE_URL
except ImportError:
    from models import Base, SecuritySettings
    from settings import DATABASE_URL

# Configure logging
logger = logging.getLogger(__name__)

# Create engine
engine = create_engine(
    DATABASE_URL,
    echo=False,  # Set to True for SQL query logging
    pool_pre_ping=True,
    pool_recycle=300,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Initialize the database by creating all tables."""
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Database initialized successfully")
        
        # Run migrations
        run_migrations()
        
        # Initialize default security settings
        init_default_security_settings()
        
        # Initialize default settings
        init_default_settings()
        
    except SQLAlchemyError as e:
        logger.error(f"Failed to initialize database: {e}")
        raise


def run_migrations() -> None:
    """Run database migrations."""
    try:
        with get_db_session() as db:
            # Check if channels table has required columns
            result = db.execute(text("PRAGMA table_info(channels)"))
            columns = [row[1] for row in result.fetchall()]

            # username column
            if 'username' not in columns:
                logger.info("Adding username column to channels table...")
                db.execute(text("ALTER TABLE channels ADD COLUMN username VARCHAR(255)"))
                db.commit()
                logger.info("username column added successfully")

            # for_post_creation column
            if 'for_post_creation' not in columns:
                logger.info("Adding for_post_creation column to channels table...")
                # SQLite uses 0/1 for booleans; set default to 1 (enabled)
                db.execute(text("ALTER TABLE channels ADD COLUMN for_post_creation INTEGER DEFAULT 1"))
                db.commit()
                logger.info("for_post_creation column added successfully")

            # for_subscription column
            if 'for_subscription' not in columns:
                logger.info("Adding for_subscription column to channels table...")
                db.execute(text("ALTER TABLE channels ADD COLUMN for_subscription INTEGER DEFAULT 1"))
                db.commit()
                logger.info("for_subscription column added successfully")

            # created_by column (nullable)
            if 'created_by' not in columns:
                logger.info("Adding created_by column to channels table...")
                db.execute(text("ALTER TABLE channels ADD COLUMN created_by INTEGER"))
                db.commit()
                logger.info("created_by column added successfully")

            # created_at column
            if 'created_at' not in columns:
                logger.info("Adding created_at column to channels table...")
                db.execute(text("ALTER TABLE channels ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP"))
                db.commit()
                logger.info("created_at column added successfully")

            # Check if posts table has voting_set_id column
            result = db.execute(text("PRAGMA table_info(posts)"))
            columns = [row[1] for row in result.fetchall()]

            if 'voting_set_id' not in columns:
                logger.info("Adding voting_set_id column to posts table...")
                db.execute(text("ALTER TABLE posts ADD COLUMN voting_set_id INTEGER"))
                db.commit()
                logger.info("voting_set_id column added successfully")

            # Check if settings table has required columns
            result = db.execute(text("PRAGMA table_info(settings)"))
            columns = [row[1] for row in result.fetchall()]

            # default_voting_allowed column
            if 'default_voting_allowed' not in columns:
                logger.info("Adding default_voting_allowed column to settings table...")
                db.execute(text("ALTER TABLE settings ADD COLUMN default_voting_allowed INTEGER DEFAULT 1"))
                db.commit()
                logger.info("default_voting_allowed column added successfully")

            # default_allow_vote_changes column
            if 'default_allow_vote_changes' not in columns:
                logger.info("Adding default_allow_vote_changes column to settings table...")
                db.execute(text("ALTER TABLE settings ADD COLUMN default_allow_vote_changes INTEGER DEFAULT 0"))
                db.commit()
                logger.info("default_allow_vote_changes column added successfully")
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        # Don't raise - migrations should not block startup


def init_default_security_settings() -> None:
    """Initialize default security settings if they don't exist."""
    try:
        # Default security settings
        default_settings = {
            'code_ttl_minutes': ('10', 'Time to live for voting codes in minutes'),
            'max_code_attempts': ('5', 'Maximum code attempts per user per time window'),
            'rate_limit_window_minutes': ('10', 'Time window for rate limiting in minutes'),
            'max_votes_per_user': ('1', 'Maximum votes per user per post'),
            'subscription_check_enabled': ('true', 'Enable subscription check for voting'),
            'vote_change_enabled': ('false', 'Allow users to change their votes')
        }
        
        for key, (value, description) in default_settings.items():
            SecuritySettings.set_value(key, value, description)
        
        logger.info("Default security settings initialized")
        
    except Exception as e:
        logger.error(f"Failed to initialize default security settings: {e}")


def init_default_settings() -> None:
    """Initialize default bot settings if they don't exist."""
    try:
        try:
            from .models import Settings, User
        except ImportError:
            from models import Settings, User
        
        with get_db() as db:
            # Check if global settings exist
            global_settings = db.query(Settings).filter(Settings.channel_id.is_(None)).first()
            
            if not global_settings:
                # Create default global settings
                default_settings = Settings(
                    channel_id=None,
                    parse_mode="HTML",
                    disable_web_page_preview=False,
                    disable_notification=False,
                    default_voting_allowed=True,
                    default_allow_vote_changes=False,
                    default_voting_buttons='["Yes", "No"]',
                    created_by=1  # Will be updated if admin exists
                )
                
                # Try to find an admin user to set as creator
                admin_user = db.query(User).filter(
                    User.role.in_(["admin", "superadmin"])
                ).first()
                
                if admin_user:
                    default_settings.created_by = admin_user.id
                
                db.add(default_settings)
                db.commit()
                logger.info("Default global settings initialized")
        
    except Exception as e:
        logger.error(f"Failed to initialize default settings: {e}")


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """
    Get a database session.
    
    Yields:
        Session: SQLAlchemy database session
        
    Note:
        This is a generator function that should be used with context managers
        or dependency injection frameworks.
    """
    db = SessionLocal()
    try:
        yield db
    except SQLAlchemyError as e:
        logger.error(f"Database session error: {e}")
        db.rollback()
        raise
    finally:
        db.close()


def get_db_session():
    """
    Get a database session context manager.
    
    Returns:
        ContextManager: Database session context manager
        
    Note:
        This function returns a context manager that should be used with 'with' statements.
    """
    return get_db()


def close_db() -> None:
    """Close the database engine."""
    try:
        engine.dispose()
        logger.info("Database engine closed successfully")
    except Exception as e:
        logger.error(f"Error closing database engine: {e}")


def health_check() -> bool:
    """
    Check database connectivity.
    
    Returns:
        bool: True if database is accessible, False otherwise
    """
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as e:
        logger.error(f"Database health check failed: {e}")
        return False


def get_database_info() -> dict:
    """
    Get database information for diagnostics.
    
    Returns:
        dict: Database information
    """
    try:
        with engine.connect() as conn:
            # Get table count
            result = conn.execute(text("""
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name NOT LIKE 'sqlite_%'
            """))
            tables = [row[0] for row in result.fetchall()]
            
            # Get record counts
            counts = {}
            for table in tables:
                try:
                    result = conn.execute(text(f"SELECT COUNT(*) FROM {table}"))
                    counts[table] = result.fetchone()[0]
                except Exception:
                    counts[table] = 0
            
            return {
                "url": DATABASE_URL,
                "tables": tables,
                "counts": counts,
                "healthy": health_check()
            }
    except Exception as e:
        logger.error(f"Failed to get database info: {e}")
        return {
            "url": DATABASE_URL,
            "error": str(e),
            "healthy": False
        }
