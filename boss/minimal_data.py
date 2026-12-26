"""Data minimisation for Boss AI prompts.

Only public, non-confidential lead fields ever reach the LLM.
Never include emails, phone numbers, client/quote amounts, payment records,
full pitch bodies, or any confidential client/payment details.
"""

from __future__ import annotations

ALLOWED_FIELDS = ("company_name", "trigger_summary", "package", "status", "contact_status")
MAX_FIELD_CHARS = 300


def minimal_lead(lead: dict) -> dict:
    """Return a safe, truncated copy of a lead for LLM consumption."""
    safe = {}
    for key in ALLOWED_FIELDS:
        value = lead.get(key, "")
        safe[key] = str(value if value is not None else "")[:MAX_FIELD_CHARS].strip()
    # Derive contact status without exposing actual contact values.
    if not safe.get("contact_status"):
        has_phone = bool(str(lead.get("phone", "") or "").strip()) and str(lead.get("phone", "")).strip().lower() != "not found"
        has_email = bool(str(lead.get("email", "") or "").strip()) and str(lead.get("email", "")).strip().lower() != "not found"
        safe["contact_status"] = "phone+email" if has_phone and has_email else ("phone" if has_phone else ("email" if has_email else "missing"))
    source = lead.get("url") or lead.get("source_url") or lead.get("source") or ""
    safe["source_url"] = str(source)[:300].strip()
    return safe


def minimal_leads(leads: list[dict], limit: int = 8) -> list[dict]:
    return [minimal_lead(lead) for lead in leads[:limit]]


def build_summary_prompt(leads: list[dict], language: str = "auto") -> tuple[str, str]:
    """Build system + user prompt containing ONLY minimal lead fields."""
    safe = minimal_leads(leads)
    system = (
        "You are Riwaazo Boss, AI CEO of Riwaazo Celebrations Private Limited, Lucknow. "
        "Write ONE short, plain sentence (under 25 words) introducing the list below to the Chairperson. "
        "Use simple Hinglish or English unless Hindi is explicitly requested. "
        "Use ONLY the facts in the provided data. Do NOT invent company names, contacts, "
        "prices, results, or completed work. Do NOT mention confidential details."
    )
    user = "Leads (minimal fields only):\n" + "\n".join(
        f"- {row['company_name'] or 'Unnamed'}: {row['trigger_summary'] or 'No trigger'} "
        f"[package={row['package'] or 'N/A'}, status={row['status'] or 'N/A'}]"
        for row in safe
    )
    if language == "hi":
        system += " Reply in simple Hindi (Devanagari)."
    return system, user
