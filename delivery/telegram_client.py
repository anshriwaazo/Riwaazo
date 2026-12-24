import requests
import os
import logging

log = logging.getLogger("leadradar")

def send_digest(prospects: list):
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    
    if not token or not chat_id:
        log.error("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID")
        return

    message = "Riwaazo Prospect Engine Digest:\n\n"
    for p in prospects:
        message += f"- {p.title} (Score: {p.score})\n"
        
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        requests.post(url, json={"chat_id": chat_id, "text": message})
        log.info("Successfully sent digest to Telegram")
    except Exception as e:
        log.error("Failed to send digest to Telegram: %s", e)
