"""RexOIs LEADS bot: one two-way-ready Telegram message per qualified lead.

The old one-way Scout and Researcher reports are retired. Only leads scoring
5 or more are sent. Every missing detail is literally "not found" and every
researched contact carries the exact public page URL it came from.
"""

from __future__ import annotations

import os
import logging

import requests

log = logging.getLogger("leadradar")

MIN_LEAD_SCORE = 5
MAX_MESSAGE_CHARS = 4000


def _send_telegram(token_env: str, text: str):
    default_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    token = os.getenv(token_env, "").strip() or default_token
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        log.warning("Missing Telegram credentials for %s", token_env)
        return

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={"chat_id": chat_id, "text": text[:MAX_MESSAGE_CHARS], "disable_web_page_preview": True},
            timeout=15,
        )
        resp.raise_for_status()
        log.info("Sent Telegram message via %s", token_env)
    except Exception as exc:
        log.error("Telegram send error (%s): %s", token_env, exc)


def _fmt_contact(rec: dict) -> str:
    value = str(rec.get("value") or "not found")
    loc = rec.get("label", "general")
    page = rec.get("source_page") or "not found"
    tag = "VERIFIED" if rec.get("origin") == "official" else "UNVERIFIED (directory/public)"
    return f"{value} [{loc}] [{tag}] (page: {page})"


def _contact_lines(label: str, records, icon: str) -> list[str]:
    items = [r for r in (records or []) if isinstance(r, dict) and r.get("value")]
    if not items:
        return [f"{icon} {label}: not found"]
    lines = [f"{icon} {label}:"]
    for rec in items[:5]:
        lines.append(f"  - {_fmt_contact(rec)}")
    return lines


def format_lead_message(entry: dict) -> str:
    """Build the exact single-lead LEADS message. Score must be >= 5."""
    brief = entry["brief"]
    res = entry.get("research", {})
    item = entry["item"]

    score = getattr(brief, "score", None)
    if score is None:
        score = entry.get("score")
    if not isinstance(score, int) or score < MIN_LEAD_SCORE:
        raise ValueError(f"Lead score below {MIN_LEAD_SCORE} or missing; message not generated")

    company = getattr(brief, "company_name", "") or res.get("company") or "not found"
    signal = getattr(brief, "trigger_summary", "") or "not found"
    reason = getattr(brief, "reason", "") or ""
    package = getattr(brief, "package_recommendation", "") or "not found"
    opener = getattr(brief, "outreach_opener", "") or "not found"
    source_url = item.url or "not found"
    platform = res.get("platform") or "Website"

    dm = res.get("decision_maker", "not found")
    if isinstance(dm, dict):
        dm_name = dm.get("name") or "not found"
        dm_role = dm.get("role") or "not found"
        dm_profile = dm.get("profile_url") or "not found"
        dm_page = dm.get("source_page") or "not found"
        dm_line = f"👤 Decision-maker: {dm_name} — {dm_role} (page: {dm_page})\n🔗 Profile: {dm_profile}"
    else:
        dm_line = "👤 Decision-maker: not found\n🔗 Profile: not found"

    phones = res.get("phones") or ([] if not isinstance(res.get("phone"), dict) else [res.get("phone")])
    emails = res.get("emails") or ([] if not isinstance(res.get("email"), dict) else [res.get("email")])
    needs_contact = not phones and not emails

    lines = [
        f"🎯 RIWAAZO LEAD — {company} (Score: {score}/10)" + (" | 📋 needs contact" if needs_contact else ""),
        f"📌 Signal: {signal}",
        f"🧠 Why this score: {reason}" if reason else None,
        f"📍 Platform: {platform}",
        f"🔗 Source: {source_url}",
        dm_line,
        *_contact_lines("Phone", phones, "📞"),
        *_contact_lines("Email", emails, "✉️"),
    ]
    lines = [l for l in lines if l is not None]
    addr = res.get("address")
    if isinstance(addr, dict):
        lines.append(f"🏠 Address: {addr.get('value','not found')} [{addr.get('label','general')}] (page: {addr.get('source_page','not found')})")
    else:
        lines.append("🏠 Address: not found")
    lines.extend([
        f"🌐 Website: {res.get('website') or 'not found'} | Contact form: {res.get('contact_form') or 'not found'}",
        f"📦 Package: {package}",
        f"✍️ Suggested opener: \"{opener}\"",
    ])
    next_steps = res.get("next_steps") or []
    if next_steps:
        lines.append("➡️ Next step: " + " | ".join(str(s)[:180] for s in next_steps[:3]))
    notes = res.get("fetch_notes") or []
    if notes:
        note = str(notes[0]).strip()
        lines.append("⚠️ " + (note[:200].rstrip() + "…" if len(note) > 200 else note))
    status = str(res.get("search_status", "ok"))
    if status.startswith("blocked"):
        lines.append("⚠️ Search blocked — queued for retry later; gaps were not filled with sample data.")
    elif status.startswith("partial"):
        lines.append("⚠️ Some free-search queries were blocked; gaps were not filled with sample data.")
    return "\n".join(lines)


def send_lead_message(entry: dict):
    """LEADS bot: one message per lead scoring >= 5."""
    text = format_lead_message(entry)
    _send_telegram("TELEGRAM_BOT_TOKEN", text)
    return text
