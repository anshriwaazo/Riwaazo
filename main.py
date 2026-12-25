import logging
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

    # Stage 1: Lucknow Signal Scout
    items = web.collect(config.get("search_limits", {}), ctx)
    items += rss.collect(config.get("search_limits", {}), ctx)

    seen_urls = set()
    unique_items = []
    for it in items:
        if it.url not in seen_urls:
            seen_urls.add(it.url)
            unique_items.append(it)

    telegram_client.send_scout_report(len(unique_items), [i.title for i in unique_items])

    # Stage 2: VP of Growth & AI Qualifier
    scored_leads = qualifier.filter_and_score(unique_items)
    log.info(f"Qualified {len(scored_leads)} Lucknow B2B leads")

    # Stage 3: Deep Contact Research & Stage 4: Plain-English Sheet + Telegram Brief
    final_leads = []
    for item, brief in scored_leads[:8]:
        if is_duplicate(item.title, item.url):
            log.info(f"Skipping duplicate: {item.title}")
            continue

        res = research_lead(item, brief.company_name)
        final_leads.append({
            "item": item,
            "brief": brief,
            "research": res,
        })
        
        mark_as_contacted(item.title, item.url)

        payload = {
            "company_name": brief.company_name,
            "trigger_summary": brief.trigger_summary,
            "package": brief.package_recommendation,
            "contact_name": res.get("contact_name", "N/A"),
            "linkedin_url": res.get("linkedin_url", "N/A"),
            "website": res.get("website", "N/A"),
            "email": res.get("email", "N/A"),
            "phone": res.get("phone", "N/A"),
            "wa_link": f"https://wa.me/{res['phone'].replace(' ', '').replace('+', '')}" if res.get("phone") and res.get("phone") != "not found" else "N/A",
            "subject": brief.email_subject,
            "body": brief.email_body,
            "dm_copy": brief.linkedin_dm,
            "status": "PENDING"
        }
        sheets_client.send_to_sheets(payload)
        
    # Check for approved leads and send emails
    approved_leads = sheets_client.get_approved_leads()
    sent_count = 0
    for lead in approved_leads:
        if sent_count >= 5: break
        from delivery.email_client import send_email
        send_email(lead['email'], lead['subject'], lead['body'])
        sheets_client.mark_as_sent(lead['row_id'])
        sent_count += 1

    telegram_client.send_research_report(final_leads)
    telegram_client.send_executive_brief(final_leads)

if __name__ == "__main__":
    run_pipeline()





