"""Boss Telegram sender: replies ONLY to the Chairperson's chat ID."""

from __future__ import annotations

import logging
import os

import requests

log = logging.getLogger("boss")

MAX_MESSAGE_CHARS = 4000


def send_telegram(text: str, token: str | None = None, chat_id: str | None = None) -> bool:
    """Send a Boss report to the Chairperson only. Never logs tokens."""
    token = (token if token is not None else os.environ.get("BOSS_BOT_TOKEN", "")).strip()
    expected_chat = os.environ.get("BOSS_CHAT_ID", "").strip()
    chat_id = (chat_id if chat_id is not None else expected_chat).strip()

    if not token or not expected_chat or chat_id != expected_chat:
        log.warning("Boss Telegram send blocked: missing credentials or chat ID mismatch")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "text": text[:MAX_MESSAGE_CHARS],
                "disable_web_page_preview": True,
            },
            timeout=15,
        )
        resp.raise_for_status()
        log.info("Boss Telegram report delivered to Chairperson")
        return True
    except Exception as exc:
        log.error("Boss Telegram delivery failed: %s", exc)
        return False
