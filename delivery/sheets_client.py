import os
import logging
import requests

log = logging.getLogger("leadradar")

def send_lead_to_sheets(lead_dict: dict):
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL", "").strip()
    # Support both secret names as requested
    secret = os.environ.get("SHEET_SECRET", "").strip() or os.environ.get("WEBHOOK_SECRET", "").strip()
    
    if not webhook_url or not secret:
        log.error("Missing SHEET_WEBHOOK_URL or SHEET_SECRET")
        return

    payload = {
        "secret": secret,
        "action": "append",
        "data": lead_dict,
    }
    
    try:
        resp = requests.post(webhook_url, json=payload, timeout=15)
        resp.raise_for_status()
        log.info(f"Successfully sent to Sheets: {resp.text}")
    except Exception as e:
        log.error(f"Failed to send to Sheets: {e}")

def update_lead_in_place(company_name: str, updates: dict) -> dict:
    """Update an existing Sheet row in place by exact company name (no duplicates).

    Caller must have Chairperson approval before calling this on live records.
    """
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL", "").strip()
    secret = os.environ.get("SHEET_SECRET", "").strip() or os.environ.get("WEBHOOK_SECRET", "").strip()
    if not webhook_url or not secret:
        log.error("Missing SHEET_WEBHOOK_URL or SHEET_SECRET for update_lead")
        return {"ok": False, "error": "Missing Sheet credentials"}

    payload = {
        "secret": secret,
        "action": "update_lead",
        "data": {"company_name": company_name, "updates": updates},
    }
    try:
        resp = requests.post(webhook_url, json=payload, timeout=15)
        resp.raise_for_status()
        return resp.json() if resp.ok else {"ok": False, "error": resp.text}
    except Exception as e:
        log.error("Failed to update lead in place: %s", e)
        return {"ok": False, "error": str(e)}


def fetch_leads(limit: int = 20) -> list[dict]:
    """Read-only: most recent leads of ANY status (newest first), with source_url."""
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL", "").strip()
    secret = os.environ.get("SHEET_SECRET", "").strip() or os.environ.get("WEBHOOK_SECRET", "").strip()
    if not webhook_url or not secret:
        return []

    try:
        resp = requests.get(
            f"{webhook_url}?secret={secret}&action=list_leads&limit={limit}",
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []
    except Exception as e:
        log.warning(f"Could not fetch leads from Sheets: {e}")
        return []


def fetch_approved_leads() -> list[dict]:
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL", "").strip()
    secret = os.environ.get("SHEET_SECRET", "").strip() or os.environ.get("WEBHOOK_SECRET", "").strip()
    if not webhook_url or not secret:
        return []

    try:
        # Assuming the Apps Script uses doGet with query params for retrieval
        resp = requests.get(f"{webhook_url}?secret={secret}&action=get_approved", timeout=15)
        resp.raise_for_status()
        return resp.json() if resp.ok else []
    except Exception as e:
        log.warning(f"Could not fetch approved leads from Sheets: {e}")
        return []

def mark_row_sent(email: str):
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL", "").strip()
    secret = os.environ.get("SHEET_SECRET", "").strip() or os.environ.get("WEBHOOK_SECRET", "").strip()
    if not webhook_url or not secret:
        return

    try:
        payload = {"secret": secret, "action": "mark_sent", "email": email}
        resp = requests.post(webhook_url, json=payload, timeout=15)
        log.info(f"Marked {email} as SENT: {resp.text}")
    except Exception as e:
        log.warning(f"Failed to mark {email} as SENT: {e}")

# Aliases
send_to_sheets = send_lead_to_sheets
get_approved_leads = fetch_approved_leads
get_leads = fetch_leads
mark_as_sent = mark_row_sent
