"""Boss/Leads Telegram sender: replies ONLY to the Chairperson's chat ID."""

from __future__ import annotations

import logging
import os

import requests

log = logging.getLogger("boss")

MAX_MESSAGE_CHARS = 4000


def _token_for_bot(bot: str | None = None) -> str:
    bot = (bot or os.environ.get("BOSS_JOB_BOT") or "boss").strip().lower()
    if bot == "leads":
        return (os.environ.get("LEADS_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if bot == "social":
        return (os.environ.get("SOCIAL_BOT_TOKEN") or os.environ.get("RESEARCHER_BOT_TOKEN") or "").strip()
    return (os.environ.get("BOSS_BOT_TOKEN") or os.environ.get("SCOUT_BOT_TOKEN") or "").strip()


def send_telegram(text: str, token: str | None = None, chat_id: str | None = None, bot: str | None = None) -> bool:
    """Send a report to the Chairperson only. Never logs tokens."""
    token = (token if token is not None else _token_for_bot(bot)).strip()
    expected_chat = (os.environ.get("BOSS_CHAT_ID") or os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    chat_id = (chat_id if chat_id is not None else expected_chat).strip()

    if not token or not expected_chat or chat_id != expected_chat:
        log.warning("Telegram send blocked: missing credentials or chat ID mismatch")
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
        log.info("Telegram report delivered to Chairperson")
        return True
    except Exception as exc:
        log.error("Telegram delivery failed: %s", exc)
        return False
