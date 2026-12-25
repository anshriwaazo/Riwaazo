import logging
import yaml
from scouts import web, rss
from research.qualifier import Qualifier
from research.researcher import research_lead
from delivery import sheets_client, telegram_client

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

    # Filter out LinkedIn job pages before Scout even reports them
    seen_urls = set()
    unique_items = []
    for it in items:
        if "/jobs/" in it.url.lower() or "https://linkedin.com" in it.url.lower():
            continue
        if it.url not in seen_urls:
            seen_urls.add(it.url)
            unique_items.append(it)

    telegram_client.send_scout_report(len(unique_items), [i.title for i in unique_items])

    # Stage 2: VP of Growth & AI Qualifier (Accepts any valid Lucknow business >= 4)
    scored_leads = qualifier.filter_and_score(unique_items)

    # Stage 3: Deep Contact Research & Stage 4: Clean Sheet + Telegram Brief
    final_leads = []
    for item, brief in scored_leads[:8]:
        res = research_lead(item, brief.company_name)
        final_leads.append({
            "item": item,
            "brief": brief,
            "research": res,
        })

        lines = [
            f"COMPANY: {brief.company_name} (Fit: {brief.score}/10)",
            f"WHY REACH OUT: {brief.trigger_summary}",
            f"BEST PACKAGE: {brief.package_recommendation}",
        ]
        if res.get("contact_name"):
            lines.append(f"CONTACT PERSON: {res['contact_name']} ({res['contact_role']})")
        if res.get("linkedin_url"):
            lines.append(f"LINKEDIN: {res['linkedin_url']}")
        if res.get("website"):
            lines.append(f"WEBSITE: {res['website']}")
        if res.get("email"):
            lines.append(f"EMAIL: {res['email']}")
        if res.get("phone"):
            lines.append(f"PHONE: {res['phone']}")
        lines.append(f"POST LINK: {item.url}")
        lines.append(f"MESSAGE TO SEND: {brief.outreach_opener}")

        sheets_client.send_to_sheets("\n".join(lines))

    telegram_client.send_research_report(final_leads)
    telegram_client.send_executive_brief(final_leads)

if __name__ == "__main__":
    run_pipeline()





