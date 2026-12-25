"""Riwaazo Boss — Stage 1: chat intent + show recent leads (READ-ONLY).

Shows the most recent leads of ANY status, newest first, with source URLs
("not found" for old rows). No records are changed. Nothing is sent to anyone
except the Chairperson's Telegram chat. LLM receives only minimal,
non-confidential lead fields.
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
    lines = ["🎯 Riwaazo Boss — most recent Lucknow leads (any status, newest first)"]
    if headline:
        lines.append(headline.strip()[:200])
    if llm_failure:
        lines.append(f"⚠️ AI summary unavailable ({llm_failure[:120]}); showing exact Sheet data.")
    for idx, lead in enumerate(minimal_leads(leads), start=1):
        name = lead["company_name"] or "Unnamed company"
        source = lead.get("source_url") or "not found"
        lines.append(
            f"{idx}. {name} | Package: {lead['package'] or 'N/A'} | Status: {lead['status'] or 'N/A'}"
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
    """Execute Stage 1. All I/O dependencies are injectable for testing."""
    fetcher = fetcher or _default_fetcher
    llm_summary = llm_summary or _default_llm_summary
    sender = sender or send_telegram
    intent_resolver = intent_resolver or resolve_intent

    intent, intent_source = intent_resolver(text)
    if intent == "help":
        report = (
            "👋 Namaste, Chairperson. I am Riwaazo Boss (Stage 1).\n"
            "You can ask me in English or Hindi: 'show leads' / 'लीड दिखाओ'.\n"
            "I read the most recent Lucknow leads (any status) from Google Sheets and report back with sources.\n"
            "I never message prospects or change records without your approval."
        )
    elif intent == "approval_required":
        report = (
            "⛔ That involves sending, publishing, spending, signing or changing records, "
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


if __name__ == "__main__":
    job = sys.argv[1] if len(sys.argv) > 1 else "show_leads"
    outcome = stage1("show leads" if job == "show_leads" else job)
    log.info(
        "Stage 1 outcome: intent=%s source=%s leads=%s sent=%s llm_failure=%s",
        outcome["intent"], outcome["intent_source"], outcome["leads_count"],
        outcome["sent"], outcome["llm_failure"],
    )
    if not outcome["sent"]:
        raise SystemExit("Boss Stage 1 could not deliver the report to the Chairperson")
