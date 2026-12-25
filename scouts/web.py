"""Web search for Lucknow corporate signals without logging in (no account, no ban risk)."""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timedelta, timezone

from ddgs import DDGS
from leadradar.models import Item

log = logging.getLogger("leadradar")

FRESHNESS = {"day": "d", "week": "w", "month": "m"}

def date_from_url(url: str) -> datetime | None:
    m = re.search(r"(?:activity[-:]|ugcPost[-:]|share[-:])(\d{18,20})", url)
    if m and "linkedin.com" in url:
        return datetime.fromtimestamp((int(m.group(1)) >> 22) / 1000, tz=timezone.utc)
    return None

def _ddgs_search(query: str, conf: dict) -> list[dict]:
    log.info("Searching: %s", query)
    res = DDGS().text(
        query,
        region=conf.get("region", "in-en"),
        timelimit=FRESHNESS.get(conf.get("freshness", "month"), "m"),
        max_results=conf.get("results_per_query", 10),
    )
    return [{"url": r["href"], "title": r.get("title", ""), "text": r.get("body", "")} for r in res or []]

def collect(conf: dict, ctx) -> list[Item]:
    budget = conf.get("max_requests", 40)
    raw: list[dict] = []

    for q in ctx.queries[:budget]:
        try:
            raw += _ddgs_search(q, conf)
        except Exception as e:
            log.warning("ddgs failed for %r: %s", q, e)
        time.sleep(1.5)

    fallback_date = datetime.now(timezone.utc) - timedelta(hours=1)
    items = []
    for r in raw:
        url = r.get("url", "")
        if not url or "/jobs/" in url.lower():
            continue
        created = date_from_url(url) or fallback_date
        source_label = "linkedin" if "linkedin.com" in url else ("instagram" if "instagram.com" in url else "web")
        items.append(
            Item(
                source=f"web:{source_label}",
                native_id=url.split("?")[0],
                url=url,
                title=r.get("title", ""),
                text=r.get("text", ""),
                author="",
                created_at=created,
            )
        )
    return items
