#!/usr/bin/env python3
"""
Database initialization script for the Telegram Voting Bot.

This script creates the database and initializes default settings.
"""
import os
import sys
from pathlib import Path

# Add the app directory to Python path
sys.path.insert(0, str(Path(__file__).parent / "app"))

try:
    from db import init_db, get_database_info
    from models import User, UserRole
    from settings import ADMIN_IDS, SUPERADMIN_IDS
except ImportError as e:
    print(f"Import error: {e}")
    print("Please ensure you're running this from the project root directory.")
    sys.exit(1)

def main():
    """Initialize the database and create default data."""
    print("=" * 60)
    print("TELEGRAM VOTING BOT - DATABASE INITIALIZATION")
    print("=" * 60)
    
    try:
        # Initialize database
        print("Initializing database...")
        init_db()
        print("✅ Database initialized successfully")
        
        # Create default admin users if specified
        if ADMIN_IDS or SUPERADMIN_IDS:
            print("\nCreating default admin users...")
            create_default_users()
            print("✅ Default users created")
        
        # Show database information
        print("\nDatabase information:")
        db_info = get_database_info()
        for key, value in db_info.items():
            if key != 'url':  # Don't show database URL for security
                print(f"  {key}: {value}")
        
        print("\n" + "=" * 60)
        print("DATABASE INITIALIZATION COMPLETE")
        print("=" * 60)
        print("\nYou can now run the bot with:")
        print("  python app/main.py")
        print("\nOr use the run script:")
        print("  python run_bot.py")
        
    except Exception as e:
        print(f"❌ Error during database initialization: {e}")
        print("\nPlease check:")
        print("1. Database file permissions")
        print("2. SQLite installation")
        print("3. Python dependencies")
        sys.exit(1)

def create_default_users():
    """Create default admin and superadmin users."""
    try:
        from db import get_db_session
        
        with get_db_session() as db:
            # Create admin users
            for admin_id in ADMIN_IDS:
                user = db.query(User).filter(User.telegram_id == admin_id).first()
                if not user:
                    user = User(
                        telegram_id=admin_id,
                        username=f"admin_{admin_id}",
                        first_name="Admin",
                        last_name="User",
                        role=UserRole.ADMIN.value,
                        created_at=datetime.utcnow()
                    )
                    db.add(user)
                    print(f"  Created admin user: {admin_id}")
                else:
                    user.role = UserRole.ADMIN.value
                    print(f"  Updated user {admin_id} to admin role")
            
            # Create superadmin users
            for superadmin_id in SUPERADMIN_IDS:
                user = db.query(User).filter(User.telegram_id == superadmin_id).first()
                if not user:
                    user = User(
                        telegram_id=superadmin_id,
                        username=f"superadmin_{superadmin_id}",
                        first_name="Superadmin",
                        last_name="User",
                        role=UserRole.SUPERADMIN.value,
                        created_at=datetime.utcnow()
                    )
                    db.add(user)
                    print(f"  Created superadmin user: {superadmin_id}")
                else:
                    user.role = UserRole.SUPERADMIN.value
                    print(f"  Updated user {superadmin_id} to superadmin role")
            
            db.commit()
            
    except Exception as e:
        print(f"  Warning: Could not create default users: {e}")

if __name__ == "__main__":
    # Import datetime here to avoid circular imports
    from datetime import datetime
    main()
