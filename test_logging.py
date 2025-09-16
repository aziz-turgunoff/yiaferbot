#!/usr/bin/env python3
"""
Simple test script to show the three logging modes.
Run this to see how clean your terminal can be!
"""

import os
import sys

# Add the app directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'app'))

from utils import setup_logging
import logging

def test_logging():
    """Test the three logging modes."""
    print("🧪 Testing Logging Modes")
    print("=" * 50)
    
    # Test QUIET mode (default - clean terminal)
    print("\n🔇 Testing QUIET mode (clean terminal):")
    setup_logging(terminal_output="QUIET")
    
    logger = logging.getLogger(__name__)
    logger.info("This INFO message should NOT appear in terminal")
    logger.warning("This WARNING message SHOULD appear in terminal")
    logger.error("This ERROR message SHOULD appear in terminal")
    
    # Test NORMAL mode
    print("\n🔊 Testing NORMAL mode (show important info):")
    setup_logging(terminal_output="NORMAL")
    
    logger = logging.getLogger(__name__)
    logger.info("This INFO message SHOULD appear in terminal")
    logger.warning("This WARNING message SHOULD appear in terminal")
    logger.error("This ERROR message SHOULD appear in terminal")
    
    # Test VERBOSE mode
    print("\n🔊 Testing VERBOSE mode (show everything):")
    setup_logging(terminal_output="VERBOSE")
    
    logger = logging.getLogger(__name__)
    logger.debug("This DEBUG message SHOULD appear in terminal")
    logger.info("This INFO message SHOULD appear in terminal")
    logger.warning("This WARNING message SHOULD appear in terminal")
    logger.error("This ERROR message SHOULD appear in terminal")
    
    print("\n" + "=" * 50)
    print("✅ Test complete!")
    print("\n📁 Check your log files:")
    print("   • Main logs: logs/bot.log")
    print("   • HTTP logs: logs/http.log")
    print("\n💡 To use in your bot, just set in .env file:")
    print("   LOG_TERMINAL_OUTPUT=QUIET    # Clean terminal")
    print("   LOG_TERMINAL_OUTPUT=NORMAL   # Show important info")
    print("   LOG_TERMINAL_OUTPUT=VERBOSE  # Show everything")

if __name__ == "__main__":
    test_logging()
