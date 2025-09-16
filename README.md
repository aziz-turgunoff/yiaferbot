# 🗳️ Telegram Voting Bot

A fully functional Telegram bot for creating and managing voting polls with deep link integration, secure verification, and comprehensive admin controls.

## ✨ Features

### 🎯 **Core Functionality**
- **Deep Link Voting**: Users click voting buttons in channel posts and get redirected to the bot
- **Secure Verification**: 6-digit code verification system with expiration
- **Subscription Checks**: Automatic channel membership verification
- **Vote Management**: Support for vote changes and revocation
- **Real-time Updates**: Live vote count updates

### 🔧 **Admin Features**
- **Post Creation**: Create posts with custom or predefined voting buttons
- **Voting Sets**: Reusable button configurations for consistent polls
- **Channel Management**: Manage multiple channels
- **Statistics**: Comprehensive analytics and CSV export
- **Security Monitoring**: Track failed attempts and suspicious activity
- **Voting Control**: Stop, restart, and update vote counts

### 👑 **Superadmin Features**
- **User Management**: Manage admin permissions
- **Channel Administration**: Add/remove channels
- **System Settings**: Global configuration management

## 🚀 Quick Start

### Prerequisites
- Python 3.8 or higher
- A Telegram Bot Token (get from [@BotFather](https://t.me/BotFather))
- Bot username (set in BotFather)
- Admin and Superadmin Telegram IDs

### Installation

1. **Clone the repository**
   ```bash
   git clone <your-repo-url>
   cd yiaferbot
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment**
   ```bash
   # Copy the example file
   cp env.example .env
   
   # Edit .env with your bot details
   BOT_TOKEN=your_bot_token_here
   BOT_USERNAME=your_bot_username_here
   ADMIN_IDS=123456789,987654321
   SUPERADMIN_IDS=123456789
   ```

4. **Initialize database**
   ```bash
   python init_db.py
   ```

5. **Start the bot**
   ```bash
   python run_bot.py
   ```

## 📱 Usage Guide

### For Users

#### Voting Process
1. **Find a post** with voting buttons in a channel
2. **Click a vote button** - you'll be redirected to the bot
3. **Subscribe to required channels** if prompted
4. **Enter the 6-digit verification code** sent by the bot
5. **Your vote is recorded** and counts are updated

#### Commands
- `/start` - Start the bot and handle deep links
- `/help` - Show help information
- `/cancel` - Cancel current operation

### For Admins

#### Admin Panel (`/admin`)
- **📝 Create Post** - Create new posts with voting buttons
- **📊 Statistics** - View voting analytics and export data
- **⚙️ Settings** - Configure bot and channel settings
- **🛡️ Security** - Monitor security and failed attempts
- **🗳️ Voting Sets** - Manage reusable button configurations
- **📤 Forward Post** - Forward existing posts with new buttons
- **⏹️ Stop Voting** - Stop voting on posts
- **▶️ Restart Voting** - Restart voting on posts
- **🔄 Update Counts** - Update vote counts

#### Post Creation
1. **Select channel** from available options
2. **Send content** (text, photo, video, or document)
3. **Choose voting buttons**:
   - Use existing voting set
   - Create custom buttons
   - No buttons
4. **Confirm and send** to channel

#### Voting Sets
- **Create sets** with predefined button configurations
- **Reuse sets** across multiple posts
- **Manage sets** (view, edit, delete)

### For Superadmins

#### Superadmin Panel (`/superadmin`)
- **👥 User Management** - Manage admin permissions
- **📢 Channel Management** - Add/remove channels
- **⚙️ System Settings** - Global configuration

#### Commands
- `/add_channel` - Add new channel to the bot
- `/list_channels` - List all managed channels

## 🏗️ Architecture

### Project Structure
```
yiaferbot/
├── app/                    # Core application
│   ├── bot.py             # Main bot class and handler registration
│   ├── models.py          # Database models and relationships
│   ├── utils.py           # Utility functions and helpers
│   ├── settings.py        # Configuration and environment variables
│   ├── db.py              # Database connection and session management
│   ├── database_functions.py # High-level database operations
│   └── handlers/          # Command and callback handlers
│       ├── user_handlers.py      # User voting flow
│       ├── superadmin_handlers.py # Superadmin functionality
│       └── admin/         # Modular admin handlers
│           ├── base.py           # Common admin functionality
│           ├── post_management.py # Post creation and management
│           ├── voting_sets.py    # Voting set management
│           ├── statistics.py     # Analytics and reporting
│           ├── settings.py       # Bot configuration
│           ├── security.py       # Security monitoring
│           └── voting_control.py # Voting control operations
├── run_bot.py             # Bot startup script
├── init_db.py             # Database initialization
├── requirements.txt       # Python dependencies
├── env.example            # Environment configuration template
└── README.md              # This file
```

### Database Models

#### Core Entities
- **User**: Telegram users with roles (user/admin/superadmin)
- **Channel**: Telegram channels where posts are published
- **Post**: Content posts with voting functionality
- **VoteButton**: Individual voting options for posts
- **Vote**: User votes with verification codes
- **VotingSet**: Reusable button configurations

#### Supporting Entities
- **Settings**: Global and channel-specific configuration
- **SecuritySettings**: Security parameters and thresholds
- **FailedAttempt**: Security monitoring and rate limiting
- **PendingVote**: Temporary vote storage with TTL

### Security Features

#### Rate Limiting
- **Code attempts**: Maximum 5 attempts per 10 minutes
- **Subscription checks**: Rate limited to prevent abuse
- **Vote creation**: Prevents spam voting

#### Verification System
- **6-digit codes**: Cryptographically secure random codes
- **10-minute expiration**: Codes expire automatically
- **Unique constraints**: One vote per user per post

#### Monitoring
- **Failed attempts tracking**: Logs suspicious activity
- **IP address logging**: For security analysis
- **User agent tracking**: Identify automated tools

## 🔧 Configuration

### Environment Variables

#### Required
- `BOT_TOKEN`: Your Telegram bot token from @BotFather
- `BOT_USERNAME`: Your bot's username (without @)

#### Optional
- `ADMIN_IDS`: Comma-separated list of admin Telegram IDs
- `SUPERADMIN_IDS`: Comma-separated list of superadmin Telegram IDs
- `LOG_LEVEL`: Logging level (DEBUG, INFO, WARNING, ERROR)
- `CSV_ENCODING`: CSV export encoding (default: utf-8)
- `CSV_DELIMITER`: CSV delimiter (default: ,)

### Database Configuration
- **SQLite**: Default database (voting_bot.db)
- **PostgreSQL**: Can be configured via DATABASE_URL
- **Migrations**: Automatic schema updates

## 📊 Analytics and Export

### Statistics Available
- **User statistics**: Vote counts, post creation, voting sets
- **Channel statistics**: Post counts, vote totals, engagement
- **Global statistics**: Overall bot usage and performance

### Export Formats
- **CSV export**: UTF-8 encoded with proper formatting
- **Vote data**: Individual vote records with user information
- **Analytics data**: Post and channel performance metrics

### Data Backup
- **Complete backup**: All data exported in structured format
- **Import functionality**: Restore from backup files
- **Data cleanup**: Automatic cleanup of old records

## 🚨 Troubleshooting

### Common Issues

#### Bot Not Responding
- Check `BOT_TOKEN` in `.env` file
- Verify internet connection
- Check bot permissions in channels

#### Buttons Not Working
- Ensure `BOT_USERNAME` is set correctly
- Check bot is added to channels
- Verify bot has admin permissions

#### Database Errors
- Run `python init_db.py` to recreate database
- Check file permissions for database file
- Verify SQLite installation

#### Permission Errors
- Check `ADMIN_IDS` and `SUPERADMIN_IDS` in `.env`
- Verify user roles in database
- Ensure bot has required permissions

### Debug Mode
Enable debug logging by setting:
```bash
LOG_LEVEL=DEBUG
```

### Testing
Use the `/test` command to verify bot functionality:
```
/test - Test bot connectivity and basic functions
```

## 🔄 Updates and Maintenance

### Regular Maintenance
- **Data cleanup**: Automatic cleanup of old records
- **Performance monitoring**: Database query optimization
- **Security updates**: Regular security parameter updates

### Backup Recommendations
- **Daily backups**: Export data using admin panel
- **Database backup**: Copy voting_bot.db regularly
- **Configuration backup**: Save .env and settings

## 🤝 Contributing

### Development Setup
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

### Code Style
- Follow PEP 8 guidelines
- Use type hints where possible
- Add docstrings to functions
- Include error handling

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

### Getting Help
- **Documentation**: Check this README and inline code comments
- **Issues**: Report bugs via GitHub issues
- **Discussions**: Use GitHub discussions for questions

### Contact
- **Maintainer**: [Your Name]
- **Email**: [your.email@example.com]
- **Telegram**: [@your_username]

---

## 🎉 Ready to Use!

Your Telegram Voting Bot is now fully configured and ready for production use. The bot provides:

- ✅ **Secure voting system** with deep link integration
- ✅ **Comprehensive admin controls** for post and voting management
- ✅ **Voting sets** for consistent poll creation
- ✅ **Real-time analytics** and data export
- ✅ **Security monitoring** and rate limiting
- ✅ **Professional architecture** with proper error handling

Start creating engaging polls and managing your community voting today! 🗳️✨
