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

    class Context:
        queries = [
            'site:https://linkedin.com "Lucknow" ("team" OR "celebration" OR "offsite" OR "annual day")',
            'site:https://linkedin.com ("Gomti Nagar" OR "Vibhuti Khand" OR "Hazratganj") ("office" OR "company" OR "startup" OR "team")',
            '"Lucknow" ("new office" OR "branch opening" OR "expansion" OR "startup" OR "IT company")',
            '"Lucknow" ("corporate event" OR "team outing" OR "anniversary" OR "launch") company',
            'site:instagram.com "Lucknow" ("office celebration" OR "team outing" OR "corporate event")',
        ]
        since = None

    ctx = Context()

    # Stage 1: Lucknow Signal Scout
    items = web.collect(config.get("search_limits", {}), ctx)
    items += rss.collect(config.get("search_limits", {}), ctx)

    # Deduplicate by URL
    seen_urls = set()
    unique_items = []
    for it in items:
        if it.url not in seen_urls:
            seen_urls.add(it.url)
            unique_items.append(it)

    telegram_client.send_scout_report(len(unique_items), [i.title for i in unique_items])

    # Stage 2: VP of Growth & AI Qualifier (Accepts any valid Lucknow B2B lead >= 4)
    scored_leads = qualifier.filter_and_score(unique_items)

    # Stage 3: Decision-Maker Research & Stage 4: Chief of Staff Delivery (Top 8)
    final_leads = []
    for item, brief in scored_leads[:8]:
        research_data = research_lead(item, brief.company_name)
        final_leads.append({
            "item": item,
            "brief": brief,
            "research": research_data,
        })

        sheet_row = (
            f"{brief.company_name} | Score: {brief.score}/10 | "
            f"Pkg: {brief.package_recommendation} | "
            f"Contact: {research_data['contact_name']} ({research_data['contact_profile']}) | "
            f"Trigger: {brief.trigger_summary} | Opener: {brief.outreach_opener}"
        )
        sheets_client.send_to_sheets(sheet_row)

    telegram_client.send_research_report(final_leads)
    telegram_client.send_executive_brief(final_leads)

if __name__ == "__main__":
    run_pipeline()


