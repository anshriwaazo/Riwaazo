"""Local retry-later queue for Stage A contact research when search is blocked.

Free search endpoints sometimes rate-limit or return challenge pages. Instead of
inventing contacts, blocked leads are queued here with the reason and can be
retried on the next run. This file never touches the live Google Sheet.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

QUEUE_PATH = Path("data/contact_retry_queue.json")


def load_queue(path: Path = QUEUE_PATH) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def enqueue(company: str, reason: str, source_url: str = "", path: Path = QUEUE_PATH) -> bool:
    """Add a blocked lead. Returns True if newly queued, False if already present."""
    name = (company or "").strip()
    if not name:
        return False
    items = load_queue(path)
    key = name.lower()
    if any(str(x.get("company", "")).strip().lower() == key for x in items):
        return False
    items.append({
        "company": name,
        "reason": (reason or "search blocked")[:300],
        "source_url": source_url or "not found",
        "queued_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "RETRY_LATER",
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def remove(company: str, path: Path = QUEUE_PATH) -> bool:
    items = load_queue(path)
    key = (company or "").strip().lower()
    kept = [x for x in items if str(x.get("company", "")).strip().lower() != key]
    if len(kept) == len(items):
        return False
    path.write_text(json.dumps(kept, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True
