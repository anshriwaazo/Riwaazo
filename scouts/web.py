"""Web search restricted to sites — this is how LinkedIn, Instagram, etc.
are covered without logging in (no account, no ban risk).

Providers:
- ddgs   : free metasearch, no key.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timedelta, timezone

from ddgs import DDGS
from leadradar.models import Item

log = logging.getLogger("leadradar")

# ddgs freshness mapping
FRESHNESS = {"day": "d", "week": "w", "month": "m"}

def date_from_url(url: str) -> datetime | None:
    """LinkedIn activity ids embed creation time; useful for filtering."""
    m = re.search(r"(?:activity[-:]|ugcPost[-:]|share[-:])(\d{18,20})", url)
    if m and "linkedin.com" in url:
        return datetime.fromtimestamp((int(m.group(1)) >> 22) / 1000, tz=timezone.utc)
    return None

def _site_label(url: str, sites: list[str]) -> str:
    for s in sites:
        if s.split("/")[0] in url:
            return s.split("/")[0]
    return "web"

def _ddgs_search(query: str, conf: dict) -> list[dict]:
    """Uses ddgs to search LinkedIn and Instagram specifically."""
    log.info("Searching: %s", query)
    # Using DDGS().text for general web search (includes LinkedIn/Instagram posts)
    res = DDGS().text(
        query,
        region=conf.get("region", "wt-wt"),
        timelimit=FRESHNESS.get(conf.get("freshness", "month"), "m"),
        max_results=conf.get("results_per_query", 10),
    )
    return [{"url": r["href"], "title": r.get("title", ""), "text": r.get("body", "")} for r in res or []]

def collect(conf: dict, ctx) -> list[Item]:
    sites: list[str] = conf.get("sites", ["linkedin.com", "instagram.com"])
    budget = conf.get("max_requests", 40)
    raw: list[dict] = []

    # Queries from context (e.g., "corporate offsite", "new branch opening")
    queries = ctx.queries[:budget]
    
    for site in sites:
        for q in queries:
            query = f"site:{site} {q}"
            try:
                raw += _ddgs_search(query, conf)
            except Exception as e:
                log.warning("ddgs failed for %r: %s", query, e)
            time.sleep(2.0) # Rate limiting to stay safe

    # Process items
    fallback_date = datetime.now(timezone.utc) - timedelta(hours=1)
    items = []
    for r in raw:
        created = date_from_url(r["url"]) or fallback_date
        items.append(
            Item(
                source=f"web:{_site_label(r['url'], sites)}",
                native_id=r["url"].split("?")[0],
                url=r["url"],
                title=r.get("title", ""),
                text=r.get("text", ""),
                author="", # Author extraction needs secondary research
                created_at=created,
            )
        )
    return items
