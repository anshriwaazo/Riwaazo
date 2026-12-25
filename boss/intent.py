"""Boss intent understanding: Gemini (primary) -> Groq (backup) -> simple commands.

Only the Chairperson's short chat text is sent to the LLM. No confidential
client, quote or payment data ever goes into an intent prompt.
"""

from __future__ import annotations

import logging
from typing import Literal

from pydantic import BaseModel

log = logging.getLogger("boss")

SHOW_TERMS = (
    "lead", "leads", "prospect", "prospects", "show", "list",
    "dikha", "dikhao", "batao", "bata", "status",
    "लीड", "लेड", "दिखा", "दिखाओ", "बताओ", "बता", "सूची", "स्थिति",
)
HELP_TERMS = ("help", "start", "madad", "मदद", "सहायता")
ACTION_TERMS = (
    "send", "email", "message", "dm", "whatsapp", "call", "publish", "post",
    "delete", "remove", "change", "update", "edit", "pay", "spend", "buy",
    "sign", "book", "approve", "quote",
    "भेज", "डिलीट", "हटा", "बदल", "भुगतान", "खर्च",
)
SIMPLE_COMMANDS = {
    "show leads", "list leads", "leads", "show prospects", "list prospects",
    "लीड दिखाओ", "दिखाओ लीड", "लीड बताओ", "help", "start", "मदद",
}

INTENT_SYSTEM = (
    "You classify a Telegram message from the Chairperson of Riwaazo Celebrations (Lucknow). "
    "Respond ONLY with JSON matching the schema. "
    "Rules: ANY request to send, email, message, publish, post, delete, change, pay, spend, "
    "sign, book or quote is 'approval_required'. "
    "ANY request in English, Hindi or Hinglish to see, list or show current leads or prospects "
    "is 'show_leads'. Greetings or asking what you can do is 'help'. Everything else is 'unknown'. "
    "Never assume an action was performed."
)


class IntentDecision(BaseModel):
    intent: Literal["show_leads", "help", "approval_required", "unknown"]


def classify_intent(text: str) -> str:
    """Deterministic approval guard + simple-command fallback (no API keys required)."""
    low = (text or "").strip().lower()
    if not low:
        return "empty"
    if low in HELP_TERMS or low.startswith("/"):
        return "help"
    if any(term in low for term in ACTION_TERMS):
        return "approval_required"
    if any(term in low for term in SHOW_TERMS):
        return "show_leads"
    return "unknown"


def resolve_intent(text: str, llm=None) -> tuple[str, str]:
    """Return (intent, source). Gemini -> Groq via core/llm.py, fallback simple."""
    guard = classify_intent(text)
    if guard in ("approval_required", "help", "empty"):
        return guard, "guard"
    if (text or "").strip().lower() in SIMPLE_COMMANDS:
        return guard, "simple"

    try:
        if llm is None:
            from core.llm import LLM  # Gemini primary, Groq backup, >=18s Groq pacing

            llm = LLM()
        decision = llm.parse(
            system=INTENT_SYSTEM,
            user=f"Chairperson message: {(text or '').strip()[:500]}",
            schema=IntentDecision,
        )
        return decision.intent, "llm"
    except Exception as exc:
        log.warning("LLM intent classification unavailable (%s); using simple-command fallback", exc)
        return (guard if guard == "show_leads" else "unknown"), "fallback"
