"""
Admin Handlers Package

This package contains modular admin handlers for the Telegram Voting Bot.
"""

from .base import *
from .post_management import *
from .statistics import *
from .settings import *
from .security import *
from .voting_control import *
from .voting_sets import *

__all__ = [
    # Post management
    'admin_command',
    'create_post_command',
    'cancel_creation',
    'channel_selected',
    'content_received',
    'voting_set_selected',
    'confirm_post',
    'create_and_send_post',
    'send_post_to_channel',
    'post_selected',
    'manage_posts_callback_handler',
    'manage_posts_command',
    'send_post_now',
    
    # Statistics
    'stats_command',
    'stats_inline_handler',
    'stats_overall_command',
    'stats_channel_callback',
    
    # Settings
    'settings_command',
    'settings_callback_handler',
    
    # Security
    'security_monitor_command',
    'security_callback_handler',
    
    # Voting control
    'stop_voting_command',
    'stop_voting_channel_callback',
    'stop_vote_for_post_callback',
    'restart_voting_command',
    'restart_voting_channel_callback',
    'restart_vote_for_post_callback',
    'update_counts_command',
    'update_counts_channel_callback',
    'update_counts_for_post_callback',
    
    # Voting sets
    'voting_sets_callback_handler',
    'view_voting_set',
    'voting_set_creation_message_handler',
    
    # Main callback handlers
    'admin_callback_handler',
    'stats_callback_handler',
    'settings_callback_handler',
    'security_callback_handler',
    'voting_control_callback_handler',
    'post_management_callback_handler',
    
    # Utility functions
    '_reply_text',
    'admin_cancel_callback',
    'general_cancel_handler',
]
