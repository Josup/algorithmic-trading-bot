"""
Telegram notification helper.
Direct HTTP POST — no external SDKs.
"""

import os
import logging
import requests as _requests

log = logging.getLogger(__name__)


def notify(msg: str):
    """Send a plain-text Telegram message. Silent fail on any error."""
    try:
        token = os.getenv("TELEGRAM_TOKEN")
        chat_id = os.getenv("TELEGRAM_CHAT_ID")
        if not token or not chat_id:
            return
        _requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": msg},
            timeout=5,
        )
    except Exception as e:
        log.debug(f"Telegram notify failed: {e}")
