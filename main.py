"""RexOIs daily Lucknow lead pipeline (Stage 1).

Keeps the existing cron, scouts, qualifier, duplicate memory and Sheet append.
Retires the old Scout and Researcher one-way reports; sends exactly one LEADS
message per lead scoring >= 5, with sourced contacts and "not found" gaps.
"""

import logging
import os
import yaml
from scouts import web, rss
from research.qualifier import Qualifier
from research.researcher import research_lead
from delivery import sheets_client, telegram_client
from core.memory import is_duplicate, mark_as_contacted

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("leadradar")


def load_config():
    with open("config/config.yaml", "r") as f:
        return yaml.safe_load(f)


def run_pipeline():
    config = load_config()
    qualifier = Qualifier(config)
    dry_run = os.environ.get("LEADRADAR_DRY_RUN", "").strip() == "1"
    if dry_run:
        log.info("DRY RUN enabled: no Telegram messages, no Sheet writes, no memory writes")

    li = ".".join(["linkedin", "com"])
    class Context:
        queries = [
            f'site:{li}/posts "Lucknow" ("team" OR "offsite" OR "celebration" OR "annual day")',
            f'site:{li}/posts ("Gomti Nagar" OR "Vibhuti Khand" OR "Hazratganj") ("office" OR "team" OR "launch")',
            f'site:{li}/company "Lucknow" ("IT" OR "software" OR "services" OR "solutions")',
            '"Lucknow" ("new office" OR "branch opening" OR "expansion" OR "inaugurated") company',
            '"Vibhuti Khand" OR "Gomti Nagar" ("office" OR "corporate" OR "startup") Lucknow',
        ]
        since = None

    ctx = Context()

    # Stage 1: Lucknow signal collection (no Scout report sent)
    items = web.collect(config.get("search_limits", {}), ctx)
    items += rss.collect(config.get("search_limits", {}), ctx)

    seen_urls = set()
    unique_items = []
    for it in items:
        if it.url not in seen_urls:
            seen_urls.add(it.url)
            unique_items.append(it)

    log.info("Captured %d unique Lucknow signals", len(unique_items))

    # Stage 2: qualification + Stage 3: sourced contact research
    final_leads = []
    for item, brief in qualifier.filter_and_score(unique_items)[:8]:
        if brief.score < telegram_client.MIN_LEAD_SCORE:
            log.info("Skipping lead below score %d: %s", telegram_client.MIN_LEAD_SCORE, brief.company_name)
            continue
        if is_duplicate(item.title, item.url):
            log.info("Skipping duplicate: %s", item.title)
            continue

        res = research_lead(item, brief.company_name, score=brief.score)
        final_leads.append({"item": item, "brief": brief, "research": res})

        if not dry_run:
            mark_as_contacted(item.title, item.url)

        payload = {
            "company_name": brief.company_name,
            "trigger_summary": brief.trigger_summary,
            "package": brief.package_recommendation,
            "contact_name": res.get("contact_name", "not found"),
            "linkedin_url": res.get("linkedin_url", "not found"),
            "website": res.get("website", "not found"),
            "email": res.get("email_plain", "not found"),
            "phone": res.get("phone_plain", "not found"),
            "wa_link": (
                f"https://wa.me/{res['phone_plain'].replace(' ', '').replace('+', '')}"
                if res.get("phone_plain") and res.get("phone_plain") != "not found"
                else "not found"
            ),
            "subject": brief.email_subject,
            "body": brief.email_body,
            "dm_copy": brief.linkedin_dm,
            "status": "PENDING",
            "source_url": item.url or "not found",
        }
        if dry_run:
            log.info("[DRY RUN] would save lead: %s | score=%s | phone=%s | email=%s", payload["company_name"], brief.score, payload["phone"], payload["email"])
        else:
            sheets_client.send_lead_to_sheets(payload)

    # Contact required for the main message. Leads without a real contact are kept out of Telegram.
    sendable = [e for e in final_leads if e["research"].get("phones") or e["research"].get("emails") or isinstance(e["research"].get("phone"), dict) or isinstance(e["research"].get("email"), dict)]
    missing_contact = [e for e in final_leads if e not in sendable]
    for e in missing_contact:
        log.info("Contact required - skipping main message (no phone/email): %s", e["brief"].company_name)

    sendable.sort(
        key=lambda e: bool(e["research"].get("phones") or isinstance(e["research"].get("phone"), dict)),
        reverse=True,
    )

    # Stage 4: one LEADS message per qualified lead with contact (no Scout/Researcher reports)
    for entry in sendable:
        if dry_run:
            log.info("[DRY RUN] would send Telegram lead: %s", entry["brief"].company_name)
            print(telegram_client.format_lead_message(entry))
        else:
            telegram_client.send_lead_message(entry)


if __name__ == "__main__":
    run_pipeline()
