import requests
import json
import os
import logging

log = logging.getLogger("leadradar")

def send_to_sheets(data: dict):
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL")
    secret = os.environ.get("WEBHOOK_SECRET")
    
    if not webhook_url or not secret:
        log.error("Missing SHEET_WEBHOOK_URL or WEBHOOK_SECRET")
        return

    payload = {
        "secret": secret,
        "message": data
    }
    
    try:
        response = requests.post(webhook_url, json=payload)
        response.raise_for_status()
        log.info("Successfully sent to Sheets")
    except Exception as e:
        log.error("Failed to send to Sheets: %s", e)
