"""Decision-Maker Intelligence Researcher using free DuckDuckGo (ddgs) search."""

import logging
import time
from ddgs import DDGS
from leadradar.models import Item

log = logging.getLogger("leadradar")

def research_lead(item: Item, company_name: str = "") -> dict:
    """Searches site:linkedin.com/in for Lucknow HR, Admin, People Ops, or Founder profiles."""
    target = company_name.strip() if company_name and company_name.lower() != "unknown" else item.title.split("|")[0].split("-")[0].strip()
    log.info(f"Researching Lucknow decision-maker for: {target}")

    result = {
        "company": target,
        "contact_name": "Not found",
        "contact_role": "HR / Admin / Founder",
        "contact_profile": "Not found",
        "research_source": item.url,
    }

    if not target:
        return result

    query = f'site:linkedin.com/in "{target}" "Lucknow" (HR OR "Human Resources" OR Admin OR "People" OR Founder OR Director)'
    try:
        with DDGS() as ddgs:
            hits = list(ddgs.text(query, max_results=3))
        if hits:
            top = hits[0]
            title_parts = top.get("title", "").split("-")
            result["contact_name"] = title_parts[0].strip() if title_parts else "LinkedIn Contact"
            result["contact_role"] = title_parts[1].strip() if len(title_parts) > 1 else "HR / Admin / Founder"
            result["contact_profile"] = top.get("href", "Not found")
        time.sleep(1.5)
    except Exception as e:
        log.warning(f"Decision-maker lookup failed for {target}: {e}")

    return result
