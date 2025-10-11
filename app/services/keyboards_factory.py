"""
Professional keyboard factory for creating inline keyboards with beautiful layouts.
"""

from typing import List, Dict, Any, Optional, Union
from telegram import InlineKeyboardButton, InlineKeyboardMarkup


class KeyboardFactory:
    """Factory for creating professional inline keyboards with flexible layouts."""
    
    def create_voting_keyboard(self, voting_options: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
        """Create voting keyboard with options."""
        keyboard: List[List[InlineKeyboardButton]] = []
        
        for option in voting_options:
            label = option.get('label', 'Unknown')
            keyboard.append([
                InlineKeyboardButton(
                    text=label,
                    callback_data=f"vote:{label}"
                )
            ])
        
        return InlineKeyboardMarkup(keyboard)

    def create_voting_post_keyboard(self, voting_options: List[Dict[str, Any]], 
                                  vote_counts: List[Dict[str, Any]], 
                                  bot_username: str, 
                                  source_message_id: Optional[int] = None) -> InlineKeyboardMarkup:
        """Create voting keyboard with deeplink buttons for channel posts."""
        keyboard: List[List[InlineKeyboardButton]] = []
        
        # Create buttons for each voting option
        for option in voting_options:
            # Get vote count for this option
            count = 0
            for stat in vote_counts:
                if stat.get('name') == option.get('name'):
                    count = stat.get('votes_count', 0)
                    break
            
            # Create deeplink URL
            deep_link_url = f"https://t.me/{bot_username}?start=vote_{option.get('id')}"
            
            # Add post attribution if provided
            if source_message_id:
                deep_link_url += f"_p_{source_message_id}"
            
            # Create button with option name and vote count
            button_text = f"{option.get('name')} ({count})"
            keyboard.append([
                InlineKeyboardButton(
                    text=button_text,
                    url=deep_link_url
                )
            ])
        
        # Arrange buttons in 2 columns for better visual balance
        return self._arrange_buttons_in_columns(keyboard, 2)

    def create_voting_set_selection_keyboard(self, voting_sets: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
        """Create voting set selection keyboard for admin use."""
        keyboard: List[List[InlineKeyboardButton]] = []
        
        # Group voting sets into rows of 2
        for i in range(0, len(voting_sets), 2):
            row = []
            row.append(InlineKeyboardButton(
                text=f"🗳️ {voting_sets[i]['name']}",
                callback_data=f"select_voting_set:{voting_sets[i]['id']}"
            ))
            
            if i + 1 < len(voting_sets):
                row.append(InlineKeyboardButton(
                    text=f"🗳️ {voting_sets[i + 1]['name']}",
                    callback_data=f"select_voting_set:{voting_sets[i + 1]['id']}"
                ))
            
            keyboard.append(row)
        
        # Add cancel button
        keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="admin:cancel")])
        
        return InlineKeyboardMarkup(keyboard)

    def create_subscription_keyboard(self, channel_link: str) -> InlineKeyboardMarkup:
        """Create subscription check keyboard."""
        keyboard: List[List[InlineKeyboardButton]] = [
            [InlineKeyboardButton(
                text="📢 Kanalga a'zo bo'lish",
                url=channel_link
            )],
            [InlineKeyboardButton(
                text="✅ Tekshirish",
                callback_data="check_subscription"
            )]
        ]
        
        return InlineKeyboardMarkup(keyboard)

    def _arrange_buttons_in_columns(self, buttons: List[List[InlineKeyboardButton]], 
                                   columns: int) -> InlineKeyboardMarkup:
        """Arrange buttons in specified number of columns."""
        if not buttons:
            return InlineKeyboardMarkup([])
        
        # Flatten the buttons list
        flat_buttons = []
        for row in buttons:
            flat_buttons.extend(row)
        
        # Arrange in columns
        arranged_keyboard = []
        for i in range(0, len(flat_buttons), columns):
            row = flat_buttons[i:i + columns]
            arranged_keyboard.append(row)
        
        return InlineKeyboardMarkup(arranged_keyboard)

    def create_subscription_check_keyboard(
        self,
        channel_title: str,
        channel_username: Optional[str],
        post_id: int,
        button_id: int,
        channel_chat_id: Optional[int] = None,
        post_message_id: Optional[int] = None
    ) -> InlineKeyboardMarkup:
        """Create subscription check keyboard with embedded vote context."""
        subscribe_url: Optional[str] = None
        if channel_username:
            subscribe_url = f"https://t.me/{channel_username}"
        elif channel_chat_id is not None and post_message_id is not None:
            # Build deep link to the specific post in a private channel using t.me/c/<internal_id>/<message_id>
            # internal_id is chat_id without the -100 prefix
            internal_id = str(abs(channel_chat_id))
            if internal_id.startswith("100"):
                internal_id = internal_id[3:]
            subscribe_url = f"https://t.me/c/{internal_id}/{post_message_id}"

        keyboard: List[List[InlineKeyboardButton]] = [
            [InlineKeyboardButton(
                text=f"✅ {channel_title}'ga obuna bo'lish",
                url=subscribe_url
            )] if subscribe_url else [],
            [InlineKeyboardButton(
                text="🔄 Obunani tekshirish",
                callback_data=f"check_subs:{post_id}:{button_id}"
            )],
            [InlineKeyboardButton(
                text="❌ Bekor qilish",
                callback_data="cancel_vote"
            )]
        ]

        return InlineKeyboardMarkup(keyboard)

    def create_multi_subscription_check_keyboard(
        self,
        channels: List[Dict[str, Optional[Union[str, int]]]],
        post_id: int,
        button_id: int
    ) -> InlineKeyboardMarkup:
        """Create subscription check keyboard for multiple channels.

        channels: list of dicts with keys:
          - title: str
          - username: Optional[str]
          - chat_id: Optional[int]
          - post_message_id: Optional[int] (only relevant for the post's channel)
        """
        buttons: List[List[InlineKeyboardButton]] = []

        # Add one subscribe button per channel
        for ch in channels:
            title = str(ch.get('title') or 'Channel')
            username = ch.get('username')
            chat_id = ch.get('chat_id')
            post_message_id = ch.get('post_message_id')

            subscribe_url: Optional[str] = None
            if isinstance(username, str) and username:
                subscribe_url = f"https://t.me/{username}"
            elif isinstance(chat_id, int) and chat_id is not None:
                internal_id = str(abs(chat_id))
                # Use specific post link if provided; else link to channel root
                if post_message_id:
                    if internal_id.startswith("100"):
                        internal_id = internal_id[3:]
                    subscribe_url = f"https://t.me/c/{internal_id}/{post_message_id}"
                else:
                    if internal_id.startswith("100"):
                        internal_id = internal_id[3:]
                    subscribe_url = f"https://t.me/c/{internal_id}"

            if subscribe_url:
                buttons.append([
                    InlineKeyboardButton(
                        text=f"✅ {title} ga obuna bo'lish",
                        url=subscribe_url
                    )
                ])

        # Action buttons
        buttons.append([
            InlineKeyboardButton(
                text="🔄 Obunani tekshirish",
                callback_data=f"check_subs:{post_id}:{button_id}"
            )
        ])
        buttons.append([
            InlineKeyboardButton(
                text="❌ Bekor qilish",
                callback_data="cancel_vote"
            )
        ])

        return InlineKeyboardMarkup(buttons)

    def create_verification_keyboard(self) -> InlineKeyboardMarkup:
        """Create verification code input keyboard."""
        keyboard: List[List[InlineKeyboardButton]] = [
            [InlineKeyboardButton(
                text="❌ Bekor qilish",
                callback_data="cancel_vote"
            )]
        ]

        return InlineKeyboardMarkup(keyboard)

    def create_admin_menu_keyboard(self) -> InlineKeyboardMarkup:
        """Create professional admin menu with organized layout."""
        keyboard: List[List[InlineKeyboardButton]] = [
            # Main actions - 2 columns
            [
                InlineKeyboardButton("📝 Create Post", callback_data="admin:create_post"),
                InlineKeyboardButton("📤 Add Voting to Post", callback_data="admin:add_voting")
            ],
            # Analytics & Settings - 2 columns
            [
                InlineKeyboardButton("📊 Statistics", callback_data="admin:stats"),
                InlineKeyboardButton("⚙️ Settings", callback_data="admin:settings")
            ],
            # Security & Voting - 2 columns
            [
                InlineKeyboardButton("🛡️ Security", callback_data="admin:security"),
                InlineKeyboardButton("🗳️ Voting Sets", callback_data="admin:voting_sets")
            ],
            # Voting Control - 3 columns for better balance
            [
                InlineKeyboardButton("⏹️ Stop", callback_data="admin:stop_voting"),
                InlineKeyboardButton("▶️ Restart", callback_data="admin:restart_voting"),
                InlineKeyboardButton("🔄 Update", callback_data="admin:update_counts")
            ]
        ]

        return InlineKeyboardMarkup(keyboard)

    def create_superadmin_menu_keyboard(self) -> InlineKeyboardMarkup:
        """Create professional superadmin menu with organized layout."""
        keyboard: List[List[InlineKeyboardButton]] = [
            # Broadcast - single column for visibility
            [InlineKeyboardButton("📣 Broadcast Message", callback_data="superadmin:broadcast")],
            # Channel Management - 2 columns
            [
                InlineKeyboardButton("📢 Add Channel", callback_data="superadmin:add_channel"),
                InlineKeyboardButton("📋 List Channels", callback_data="superadmin:list_channels")
            ],
            # System Management - 2 columns
            [
                InlineKeyboardButton("⚙️ System Settings", callback_data="superadmin:system_settings"),
                InlineKeyboardButton("🔧 Bot Configuration", callback_data="superadmin:bot_config")
            ],
            # User & Stats - 2 columns
            [
                InlineKeyboardButton("👥 User Management", callback_data="superadmin:users"),
                InlineKeyboardButton("📊 System Stats", callback_data="superadmin:system_stats")
            ],
            # Navigation - single column for emphasis
            [InlineKeyboardButton("🔙 Back to Admin", callback_data="superadmin:back_to_admin")]
        ]

        return InlineKeyboardMarkup(keyboard)

    def create_channel_selection_keyboard(self, channels: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
        """Create channel selection keyboard with organized layout."""
        keyboard: List[List[InlineKeyboardButton]] = []
        
        # Group channels into rows of 2 for better visual balance
        for i in range(0, len(channels), 2):
            row = []
            row.append(InlineKeyboardButton(
                text=f"📢 {channels[i]['title']}",
                callback_data=f"channel:{channels[i]['id']}"
            ))
            
            # Add second channel if available
            if i + 1 < len(channels):
                row.append(InlineKeyboardButton(
                    text=f"📢 {channels[i + 1]['title']}",
                    callback_data=f"channel:{channels[i + 1]['id']}"
                ))
            
            keyboard.append(row)
        
        # Add cancel button on its own row
        keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="admin:cancel")])
        
        return InlineKeyboardMarkup(keyboard)

    def create_voting_set_keyboard(self, voting_sets: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
        """Create voting sets keyboard with organized layout."""
        keyboard: List[List[InlineKeyboardButton]] = []
        
        # Group voting sets into rows of 2
        for i in range(0, len(voting_sets), 2):
            row = []
            row.append(InlineKeyboardButton(
                text=f"🗳️ {voting_sets[i]['name']}",
                callback_data=f"voting_sets:view:{voting_sets[i]['id']}"
            ))
            
            if i + 1 < len(voting_sets):
                row.append(InlineKeyboardButton(
                    text=f"🗳️ {voting_sets[i + 1]['name']}",
                    callback_data=f"voting_sets:view:{voting_sets[i + 1]['id']}"
                ))
            
            keyboard.append(row)
        
        # Action buttons in organized layout
        keyboard.extend([
            [
                InlineKeyboardButton("➕ Create New", callback_data="voting_sets:create"),
                InlineKeyboardButton("🔙 Back", callback_data="admin:back")
            ]
        ])
        
        return InlineKeyboardMarkup(keyboard)

    def create_post_management_keyboard(self, posts: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
        """Create post management keyboard with organized layout."""
        keyboard: List[List[InlineKeyboardButton]] = []
        
        # Group posts into rows of 2
        for i in range(0, len(posts), 2):
            row = []
            row.append(InlineKeyboardButton(
                text=posts[i]['title'],
                callback_data=f"edit:post:{posts[i]['id']}"
            ))
            
            if i + 1 < len(posts):
                row.append(InlineKeyboardButton(
                    text=posts[i + 1]['title'],
                    callback_data=f"edit:post:{posts[i + 1]['id']}"
                ))
            
            keyboard.append(row)
        
        # Action buttons
        keyboard.extend([
            [
                InlineKeyboardButton("🔙 Back", callback_data="admin:back"),
                InlineKeyboardButton("➕ New Post", callback_data="admin:create_post")
            ]
        ])
        
        return InlineKeyboardMarkup(keyboard)

    def create_confirmation_keyboard(self, confirm_text: str = "✅ Confirm", 
                                   cancel_text: str = "❌ Cancel") -> InlineKeyboardMarkup:
        """Create confirmation keyboard with centered buttons."""
        keyboard: List[List[InlineKeyboardButton]] = [
            [
                InlineKeyboardButton(cancel_text, callback_data="admin:cancel"),
                InlineKeyboardButton(confirm_text, callback_data="confirm:yes")
            ]
        ]
        
        return InlineKeyboardMarkup(keyboard)

    def create_navigation_keyboard(self, back_callback: str = "admin:back",
                                 home_callback: str = "admin:home") -> InlineKeyboardMarkup:
        """Create navigation keyboard with back and home buttons."""
        keyboard: List[List[InlineKeyboardButton]] = [
            [
                InlineKeyboardButton("🔙 Back", callback_data=back_callback),
                InlineKeyboardButton("🏠 Home", callback_data=home_callback)
            ]
        ]
        
        return InlineKeyboardMarkup(keyboard)

    def create_action_keyboard(self, actions: List[Dict[str, str]], 
                             columns: int = 2) -> InlineKeyboardMarkup:
        """Create flexible action keyboard with specified number of columns."""
        keyboard: List[List[InlineKeyboardButton]] = []
        
        for i in range(0, len(actions), columns):
            row = []
            for j in range(columns):
                if i + j < len(actions):
                    action = actions[i + j]
                    row.append(InlineKeyboardButton(
                        text=action['text'],
                        callback_data=action['callback_data']
                    ))
            if row:
                keyboard.append(row)
        
        return InlineKeyboardMarkup(keyboard)


def get_keyboard_factory() -> KeyboardFactory:
    """Get keyboard factory instance."""
    return KeyboardFactory()
