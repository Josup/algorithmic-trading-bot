#!/usr/bin/env python3
"""
Watchdog for trading bot — ensures bot.py stays running.
Monitors every 60s, restarts if dead.
"""

import os
import sys
import subprocess
import time
import logging
from datetime import datetime
from pathlib import Path

# Setup logging
log_dir = Path(__file__).parent / "logs"
log_dir.mkdir(exist_ok=True)
log_file = log_dir / "watchdog.log"

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [watchdog] %(message)s",
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout),
    ]
)
log = logging.getLogger(__name__)

BOT_DIR = Path(__file__).parent
BOT_SCRIPT = BOT_DIR / "bot.py"
MONITOR_INTERVAL = 60  # seconds


def is_bot_running():
    """Check if bot.py process is currently running."""
    result = subprocess.run(
        ["pgrep", "-f", "python3 bot.py"],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def restart_bot():
    """Kill any existing bot process and restart it."""
    log.info("Bot not running. Restarting...")
    
    # Kill existing processes
    subprocess.run(["pkill", "-f", "python3 bot.py"], capture_output=True)
    time.sleep(1)
    
    # Start bot in background
    try:
        subprocess.Popen(
            ["python3", str(BOT_SCRIPT)],
            cwd=str(BOT_DIR),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        log.info("✓ Bot restarted successfully")
        return True
    except Exception as e:
        log.error(f"✗ Failed to restart bot: {e}")
        return False


def main():
    """Main watchdog loop."""
    log.info("Started. Monitoring bot.py every 60s...")
    
    try:
        while True:
            if not is_bot_running():
                restart_bot()
            
            time.sleep(MONITOR_INTERVAL)
    except KeyboardInterrupt:
        log.info("Watchdog stopped.")
        sys.exit(0)
    except Exception as e:
        log.error(f"Watchdog crashed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
