"""Multi-Bot Telegram Command Center for Riwaazo AI C-Suite."""

import os
import requests
import logging

log = logging.getLogger("leadradar")

def _send_telegram(token_env: str, text: str):
    default_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    token = os.getenv(token_env, "").strip() or default_token
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        log.warning(f"Missing Telegram credentials for {token_env}")
        return

    host = "api.telegram.org"
    url = f"https://{host}/bot{token}/sendMessage"
    try:
        resp = requests.post(url, json={"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True}, timeout=15)
        resp.raise_for_status()
        log.info(f"Sent Telegram message via {token_env}")
    except Exception as e:
        log.error(f"Telegram send error ({token_env}): {e}")

def send_scout_report(raw_count: int, sample_titles: list[str]):
    """Bot 1: Lucknow Signal Scout Radar."""
    if raw_count == 0:
        msg = "📡 [Lucknow Signal Scout]\nScanned LinkedIn & Google News RSS for Lucknow triggers. 0 new signals found."
    else:
        lines = "\n".join([f"• {t[:80]}" for t in sample_titles[:5]])
        msg = f"📡 [Lucknow Signal Scout]\nCaptured {raw_count} raw Lucknow signals:\n\n{lines}"
    _send_telegram("SCOUT_BOT_TOKEN", msg)

def send_research_report(leads: list[dict]):
    """Bot 2: VP of Growth & Decision-Maker Researcher."""
    if not leads:
        return
    lines = []
    for entry in leads:
        brief = entry["brief"]
        res = entry["research"]
        lines.append(
            f"🏢 {brief.company_name} (Score: {brief.score}/10)\n"
            f"👤 {res.get('contact_name', 'N/A')} ({res.get('contact_role', 'N/A')})\n"
            f"🔗 {res.get('linkedin_url', 'N/A')}"
        )
    msg = "🔍 [VP of Growth & Researcher — Lucknow]\n\n" + "\n\n".join(lines)
    _send_telegram("RESEARCHER_BOT_TOKEN", msg)

def send_executive_brief(leads: list[dict]):
    """Bot 3: Riwaazo AI Chief of Staff Executive Brief."""
    if not leads:
        _send_telegram("TELEGRAM_BOT_TOKEN", "📋 [Riwaazo Chief of Staff — Lucknow]\nScan complete. No 7+ B2B Lucknow leads qualified today.")
        return

    for entry in leads:
        brief = entry["brief"]
        res = entry["research"]
        item = entry["item"]
        msg = (
            f"🎯 RIWAAZO LUCKNOW PROSPECT ({brief.score}/10)\n"
            f"Company: {brief.company_name}\n"
            f"Trigger: {brief.trigger_summary}\n"
            f"Package: {brief.package_recommendation}\n"
            f"Decision-Maker: {res.get('contact_name', 'N/A')} — {res.get('linkedin_url', 'N/A')}\n"
            f"Source: {item.url}\n\n"
            f"✍️ Suggested Opener:\n\"{brief.outreach_opener}\""
        )
        _send_telegram("TELEGRAM_BOT_TOKEN", msg)


