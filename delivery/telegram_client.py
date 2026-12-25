import os
import requests
import logging

log = logging.getLogger("leadradar")

def send_digest(prospects):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        log.warning("Telegram credentials missing")
        return

    if not prospects:
        message = "Riwaazo Prospect Engine: No new leads found today."
    else:
        message = f"Riwaazo Prospect Engine: Found {len(prospects)} leads!\n\n"
        for p in prospects:
            title = p.get("title", "Untitled") if isinstance(p, dict) else getattr(p, "title", "Untitled")
            score = p.get("score", "N/A") if isinstance(p, dict) else getattr(p, "score", "N/A")
            message += f"- {title} (Score: {score})\n"

    host = "api.telegram.org"
    url = f"https://{host}/bot{token}/sendMessage"
    try:
        resp = requests.post(url, json={"chat_id": chat_id, "text": message}, timeout=15)
        resp.raise_for_status()
        log.info("Successfully sent digest to Telegram")
    except Exception as e:
        log.error(f"Failed to send Telegram digest: {e}")

