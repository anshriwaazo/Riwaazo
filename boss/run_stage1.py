"""Riwaazo Boss / Leads - Stage 2: show leads + approved in-place re-research.

Shows the most recent leads of ANY status, newest first, with source URLs.
Re-research runs ONLY when explicitly dispatched after Chairperson confirmation
and updates the existing Sheet row in place (no duplicate). Nothing is sent to
prospects. LLM receives only minimal, non-confidential lead fields.
"""

from __future__ import annotations

import logging
import sys

from boss.intent import classify_intent, resolve_intent
from boss.minimal_data import build_summary_prompt, minimal_leads
from boss.telegram_out import send_telegram

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("boss")


def format_report(leads: list[dict], headline: str, llm_failure: str = "") -> str:
    """Render lead facts deterministically; never fabricate contacts or prices."""
    lines = ["📋 Riwaazo Leads — most recent Lucknow leads (any status, newest first)"]
    if headline:
        lines.append(headline.strip()[:200])
    if llm_failure:
        lines.append(f"⚠️ AI summary unavailable ({llm_failure[:120]}); showing exact Sheet data.")
    for idx, lead in enumerate(minimal_leads(leads, limit=10), start=1):
        name = lead["company_name"] or "Unnamed company"
        source = lead.get("source_url") or "not found"
        contact = lead.get("contact_status") or "not found"
        lines.append(
            f"{idx}. {name} | Package: {lead['package'] or 'N/A'} | Status: {lead['status'] or 'N/A'} | Contact: {contact}"
        )
        if lead["trigger_summary"]:
            lines.append(f"   Trigger: {lead['trigger_summary']}")
        lines.append(f"   Source: {source}")
    lines.append("No messages were sent outside this chat. No records were changed. Source: Google Sheets (all statuses).")
    return "\n".join(lines)


def _default_fetcher() -> list[dict]:
    from delivery.sheets_client import fetch_leads

    return fetch_leads(limit=20)


def _default_llm_summary(leads: list[dict]) -> str:
    from pydantic import BaseModel, Field

    from core.llm import LLM

    class LeadHeadline(BaseModel):
        headline: str = Field(..., max_length=200)

    system, user = build_summary_prompt(leads)
    result = LLM().parse(system=system, user=user, schema=LeadHeadline)
    return result.headline.strip()


def stage1(
    text: str = "show leads",
    fetcher=None,
    llm_summary=None,
    sender=None,
    intent_resolver=None,
) -> dict:
    """Execute Stage 1 show-leads flow. All I/O dependencies are injectable for testing."""
    fetcher = fetcher or _default_fetcher
    llm_summary = llm_summary or _default_llm_summary
    sender = sender or send_telegram
    intent_resolver = intent_resolver or resolve_intent

    intent, intent_source = intent_resolver(text)
    if intent == "help":
        report = (
            "👋 Namaste, Chairperson. I am Riwaazo Boss (Stage 2).\n"
            "You can ask me in English or Hindi: 'show leads' / 'लीड दिखाओ'.\n"
            "I read the most recent Lucknow leads (any status) from Google Sheets and report back with sources.\n"
            "I never message prospects or change records without your approval."
        )
    elif intent == "approval_required":
        report = (
            "🔒 That involves sending, publishing, spending, signing or changing records, "
            "which needs your explicit approval and is not enabled in Stage 1.\n"
            "What was NOT done: nothing was sent, changed, published or paid for.\n"
            "What I need from you: confirm the exact action and recipient details, then approve it. "
            "I can still show Lucknow leads with 'show leads'."
        )
    elif intent != "show_leads":
        report = (
            "I received your message, but Stage 1 can only show leads "
            "(try 'show leads' or 'लीड दिखाओ').\n"
            "What was NOT done: drafting, searching, status updates, quotes or sending anything.\n"
            "What I need from you: approve the next stage you want built, or ask to see leads now."
        )
    else:
        try:
            leads = fetcher() or []
        except Exception as exc:
            report = (
                f"⚠️ Could not read Google Sheets: {exc}\n"
                "Nothing was changed or sent. Check SHEET_WEBHOOK_URL / SHEET_SECRET and try again."
            )
            sent = sender(report) is not False
            return {
                "intent": intent, "intent_source": intent_source, "leads_count": 0,
                "report": report, "sent": sent, "llm_failure": "sheet_read_failed",
            }

        if not leads:
            report = "No Lucknow leads in the Sheet right now. Nothing was changed or sent."
            sent = sender(report) is not False
            return {
                "intent": intent, "intent_source": intent_source, "leads_count": 0,
                "report": report, "sent": sent, "llm_failure": "",
            }

        llm_failure = ""
        try:
            headline = llm_summary(leads)
        except Exception as exc:
            headline = ""
            llm_failure = str(exc)
            log.warning("Boss LLM summary failed: %s", exc)
        report = format_report(leads, headline, llm_failure)
        sent = sender(report) is not False
        return {
            "intent": intent, "intent_source": intent_source, "leads_count": len(leads),
            "report": report, "sent": sent, "llm_failure": llm_failure,
        }

    sent = sender(report) is not False
    return {
        "intent": intent, "intent_source": intent_source, "leads_count": 0,
        "report": report, "sent": sent, "llm_failure": "",
    }


def _match_company(leads: list[dict], company: str) -> dict | None:
    name = (company or "").strip().lower()
    if not name:
        return None
    exact = [l for l in leads if str(l.get("company_name", "")).strip().lower() == name]
    if exact:
        return exact[0]
    partial = [l for l in leads if name in str(l.get("company_name", "")).strip().lower() or str(l.get("company_name", "")).strip().lower() in name]
    return partial[0] if partial else None


def research_company_job(
    company: str,
    fetcher=None,
    researcher_fn=None,
    updater=None,
    sender=None,
) -> dict:
    """Re-research one company and update the existing Sheet row in place. No duplicates."""
    fetcher = fetcher or _default_fetcher
    sender = sender or send_telegram
    if updater is None:
        from delivery.sheets_client import update_lead_in_place as updater
    if researcher_fn is None:
        from leadradar.models import Item
        from research.researcher import research_lead

        def researcher_fn(lead_row):
            item = Item(
                source="sheet:rerun",
                url=str(lead_row.get("url") or lead_row.get("source_url") or ""),
                title=str(lead_row.get("company_name") or company),
                snippet=str(lead_row.get("trigger_summary") or ""),
            )
            return research_lead(item, str(lead_row.get("company_name") or company))

    try:
        leads = fetcher() or []
    except Exception as exc:
        report = f"⚠️ Could not read Google Sheets for re-research: {exc}\nNothing was changed."
        sent = sender(report) is not False
        return {"job": "research_company", "company": company, "updated": False, "sent": sent, "report": report}

    row = _match_company(leads, company)
    if not row:
        report = f"⚠️ Could not find '{company}' in the Sheet. Nothing was changed.\nTry 'show leads' to see exact company names."
        sent = sender(report) is not False
        return {"job": "research_company", "company": company, "updated": False, "sent": sent, "report": report}

    try:
        result = researcher_fn(row)
    except Exception as exc:
        report = f"⚠️ Re-research failed for {row.get('company_name', company)}: {exc}\nNothing was changed."
        sent = sender(report) is not False
        return {"job": "research_company", "company": company, "updated": False, "sent": sent, "report": report}

    payload = {
        "company_name": row.get("company_name") or company,
        "trigger_summary": row.get("trigger_summary", ""),
        "package": row.get("package", ""),
        "status": row.get("status", "PENDING") or "PENDING",
        "draft_subject": row.get("draft_subject", ""),
        "draft_body": row.get("draft_body", ""),
        "dm_copy": row.get("dm_copy", ""),
        "score": row.get("score", ""),
        "phone": result.get("phone", "not found"),
        "email": result.get("email", "not found"),
        "decision_maker": result.get("decision_maker", "not found"),
        "url": result.get("source") or row.get("url") or row.get("source_url") or "not found",
    }
    try:
        updated = bool(updater(payload))
    except Exception as exc:
        report = f"⚠️ Re-research completed but Sheet update failed for {payload['company_name']}: {exc}\nNo duplicate row was created by this step."
        sent = sender(report) is not False
        return {"job": "research_company", "company": company, "updated": False, "sent": sent, "report": report}

    if not updated:
        report = f"⚠️ Re-research completed but could not update the existing row for {payload['company_name']}. No duplicate row was created."
        sent = sender(report) is not False
        return {"job": "research_company", "company": company, "updated": False, "sent": sent, "report": report}

    phones = result.get("phones") or []
    emails = result.get("emails") or []
    phone_txt = ", ".join([f"{p.get('value')} ({p.get('label','')}, {p.get('origin','')})" for p in phones[:3]]) or payload["phone"]
    email_txt = ", ".join([f"{e.get('value')} ({e.get('label','')}, {e.get('origin','')})" for e in emails[:3]]) or payload["email"]
    report = (
        f"✅ Re-researched: {payload['company_name']}\n"
        f"Decision maker: {payload['decision_maker']}\n"
        f"Phone: {phone_txt}\n"
        f"Email: {email_txt}\n"
        f"Source: {payload['url']}\n"
        "Updated the existing Sheet row in place (no duplicate). No messages were sent to prospects."
    )
    sent = sender(report) is not False
    return {"job": "research_company", "company": company, "updated": True, "sent": sent, "report": report, "payload": payload}


def run_job(job: str = "show_leads", company: str = "", **deps) -> dict:
    job = (job or "show_leads").strip().lower()
    if job == "research_company":
        return research_company_job(company=company, **deps)
    return stage1("show leads", **{k: v for k, v in deps.items() if k in ("fetcher", "llm_summary", "sender", "intent_resolver")})


if __name__ == "__main__":
    job = sys.argv[1] if len(sys.argv) > 1 else "show_leads"
    company = sys.argv[2] if len(sys.argv) > 2 else ""
    outcome = run_job(job, company=company)
    log.info("Boss job outcome: %s", {k: v for k, v in outcome.items() if k != "report"})
    if not outcome.get("sent"):
        raise SystemExit("Boss job could not deliver the report to the Chairperson")
