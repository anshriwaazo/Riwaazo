import os
import logging
import requests

log = logging.getLogger("leadradar")

def send_lead_to_sheets(lead_dict: dict):
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL", "").strip()
    secret = os.environ.get("WEBHOOK_SECRET", "").strip()
    if not webhook_url or not secret:
        log.error("Missing SHEET_WEBHOOK_URL or WEBHOOK_SECRET")
        return

    payload = {"secret": secret, "lead": lead_dict}
    try:
        resp = requests.post(webhook_url, json=payload, timeout=15)
        resp.raise_for_status()
        log.info(f"Logged {lead_dict.get('company')} to Sheets")
    except Exception as e:
        log.error(f"Failed to send lead to Sheets: {e}")

def fetch_approved_leads() -> list[dict]:
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL", "").strip()
    secret = os.environ.get("WEBHOOK_SECRET", "").strip()
    if not webhook_url or not secret:
        return []

    try:
        resp = requests.get(webhook_url, params={"secret": secret}, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        return data.get("approved", [])
    except Exception as e:
        log.warning(f"Could not fetch approved leads from Sheets: {e}")
        return []

def mark_row_sent(row_num: int):
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL", "").strip()
    secret = os.environ.get("WEBHOOK_SECRET", "").strip()
    if not webhook_url or not secret:
        return

    try:
        requests.post(webhook_url, json={"secret": secret, "action": "mark_sent", "row": row_num}, timeout=15)
    except Exception as e:
        log.warning(f"Failed to mark row {row_num} as SENT: {e}")
        get_approved_leads = fetch_approved_leads
get_approved_leads = fetch_approved_leads
send_to_sheets = send_lead_to_sheets

