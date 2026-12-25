import requests
import json
import os
import logging

log = logging.getLogger("leadradar")

def send_to_sheets(data: dict):
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL")
    secret = os.environ.get("SHEET_SECRET")
    
    if not webhook_url or not secret:
        log.error("Missing SHEET_WEBHOOK_URL or SHEET_SECRET")
        return

    payload = {
        "action": "append",
        "secret": secret,
        "data": data
    }
    
    try:
        response = requests.post(webhook_url, json=payload)
        response.raise_for_status()
        log.info("Successfully sent to Sheets")
    except Exception as e:
        log.error("Failed to send to Sheets: %s", e)

def get_approved_leads() -> list:
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL")
    secret = os.environ.get("SHEET_SECRET")
    try:
        response = requests.get(f"{webhook_url}?secret={secret}&action=get_approved")
        return response.json() if response.ok else []
    except Exception:
        return []

def mark_as_sent(row_id: str):
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL")
    secret = os.environ.get("SHEET_SECRET")
    try:
        requests.post(webhook_url, json={"action": "mark_sent", "secret": secret, "row_id": row_id})
    except Exception:
        pass
