"""VP of Growth & AI Chief of Staff Qualifier for Lucknow Corporate Leads.

Exclusion policy (deliberately narrow):
  - competing event-management companies (event planner / event management / wedding planner)
  - government notices / ministries / tenders
  - duplicate companies
  - stale (old) or irrelevant items
Hotels, venues, banks, finance firms, schools and companies of ANY size are
valid prospects and are never rejected by this module.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field

from leadradar.models import Item

log = logging.getLogger("leadradar")


class LeadBrief(BaseModel):
    company_name: str = Field(description="Extracted private company or business name in Lucknow")
    is_valid_lucknow_b2b: bool = Field(
        description=(
            "True for ANY real organisation operating in Lucknow: private company, IT firm, startup, "
            "pharma company, hotel, venue, bank, finance/NBFC firm, agency, coworking space or corporate "
            "office - regardless of employee count (small, mid-size or large all qualify). "
            "False ONLY for government notices/departments and competing event or wedding planners."
        )
    )
    score: int = Field(
        ...,
        ge=1,
        le=10,
        description="Fit score 1-10 (give 5-10 only to a real Lucknow organisation with a real, dated event/growth signal within 45 days)",
    )
    reason: str = Field(
        default="",
        description="One short sentence explaining the score: why this is a real Lucknow prospect now (or why not).",
    )
    trigger_summary: str = Field(
        description="Clear 1-sentence plain-English explanation of who this Lucknow organisation is and the real dated signal (what happened, where in Lucknow)."
    )
    package_recommendation: str = Field(
        description="Best matching Riwaazo package (Pilot half-day, Team/Boardroom day, Offsite day, or Custom celebration)"
    )
    email_subject: str = Field(description="Short, natural email subject line mentioning their Lucknow company/milestone")
    email_body: str = Field(
        description="4-sentence plain-English personalized email from Ansh at Riwaazo Celebrations referencing their Lucknow presence and single-contract GST execution"
    )
    linkedin_dm: str = Field(description="3-sentence warm, conversational LinkedIn/WhatsApp DM referencing their Lucknow company")
    outreach_opener: str = Field(description="3-sentence conversational DM/WhatsApp opener that cites the specific signal and mentions Riwaazo's single-contract GST execution in Lucknow")


class Qualifier:
    def __init__(self, config: dict):
        self.config = config
        self.cities = config.get("company_profile", {}).get("cities", ["Lucknow"])
        self.hubs = [h.lower() for h in config.get("company_profile", {}).get("hub_locations", [])]
        self.excluded = [
            kw.lower()
            for kw in config.get("company_profile", {}).get(
                "excluded_sectors",
                ["event planner", "event management", "wedding planner",
                 "government", "govt", "ministry", "tender notice", "sarkari"],
            )
        ]
        self.max_age_days = int(config.get("search_limits", {}).get("max_age_days", 45))
        self._llm = None  # created lazily so is_noise() works without API keys

    # ------------------------------------------------------------------ #
    # Pure filters (no network, no LLM - unit-testable)
    # ------------------------------------------------------------------ #
    def is_noise(self, text: str, title: str, url: str = "") -> bool:
        """True ONLY for competing event-management companies and government notices.

        Hotels, venues, banks, finance firms, schools and large/small companies
        with event signals all return False (they pass).
        """
        combined = f"{text} {title} {url}".lower()
        return any(kw in combined for kw in self.excluded)

    @staticmethod
    def _date_from_url(url: str):
        """Derive a real timestamp from a LinkedIn activity ID (no guessing)."""
        m = re.search(r"activity-(\d+)", url or "")
        if not m:
            return None
        try:
            ts_ms = int(m.group(1)) >> 22
            return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
        except Exception:
            return None

    def is_stale(self, item: Item) -> bool:
        """True when the item is older than the configured window."""
        created = getattr(item, "created_at", None) or getattr(item, "published_at", None)
        if not created:
            created = self._date_from_url(getattr(item, "url", "") or "")
        if not created:
            return False
        if isinstance(created, str):
            try:
                created = datetime.fromisoformat(created.replace("Z", "+00:00"))
            except ValueError:
                return False
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return created < datetime.now(timezone.utc) - timedelta(days=self.max_age_days)

    def is_irrelevant(self, item: Item) -> bool:
        """True when the item mentions neither Lucknow nor one of its target hubs."""
        combined = f"{item.title} {getattr(item, 'text', '') or getattr(item, 'snippet', '')}".lower()
        return "lucknow" not in combined and not any(h in combined for h in self.hubs)

    # ------------------------------------------------------------------ #
    # LLM evaluation
    # ------------------------------------------------------------------ #
    @property
    def llm(self):
        if self._llm is None:
            from core.llm import LLM  # imported lazily: needs API keys only at evaluation time

            self._llm = LLM()
        return self._llm

    def evaluate_item(self, item: Item) -> LeadBrief | None:
        text = getattr(item, "text", "") or getattr(item, "snippet", "")
        if self.is_noise(text, item.title, item.url):
            return None
        if self.is_stale(item):
            log.info("Skipping stale item: %s", item.url)
            return None
        if self.is_irrelevant(item):
            return None

        system_prompt = (
            "You are the VP of Growth & AI Chief of Staff for Riwaazo Celebrations Private Limited in Lucknow, India.\n"
            "We organize corporate events in Lucknow (Gomti Nagar, Vibhuti Khand, Hazratganj, Shaheed Path, Indira Nagar) "
            "starting from small 5k-10k INR team lunches/celebrations up to full offsites and annual days, with single-contract GST billing.\n\n"
            "Your job:\n"
            "1. Extract the real organisation name from the search result (even if discovered via hiring, coworking, office news, hotel/venue news, banking news, or social posts in Lucknow).\n"
            "2. Set is_valid_lucknow_b2b = True for ANY real organisation operating in Lucknow: private company, startup, IT firm, pharma company, hotel, venue, bank, finance/NBFC firm, agency or corporate office. "
            "Employee count is irrelevant - small, mid-size and large organisations all qualify. "
            "Set False ONLY for government notices/departments and competing event or wedding planners.\n"
            "3. Use only a real, dated signal from within the last 45 days. If the signal is old/undated/vague, set is_valid_lucknow_b2b=False and score 1.\n"
            "4. Score 5-10 only for a real Lucknow organisation with a real dated event/growth signal. Give a short reason for the score.\n"
            "5. Write a clear, plain-English 1-sentence 'trigger_summary' naming the organisation and the real dated signal in Lucknow.\n"
            "6. Write 'email_subject', a warm 4-sentence 'email_body' signed by Ansh (Riwaazo Celebrations, Lucknow), and a 3-sentence 'linkedin_dm'. "
            "The 'outreach_opener' must cite the specific signal and mention Riwaazo's single-contract GST execution in Lucknow. Copy it to linkedin_dm if appropriate."
        )
        user_prompt = f"Title: {item.title}\nURL: {item.url}\nSnippet: {text}"

        try:
            brief = self.llm.parse(system=system_prompt, user=user_prompt, schema=LeadBrief)
            if brief and brief.is_valid_lucknow_b2b and brief.company_name.lower() not in ("unknown", "", "none"):
                return brief
        except Exception as e:
            log.warning("LLM evaluation skipped for %s: %s", item.url, e)
        return None

    def filter_and_score(self, items: list[Item]) -> list[tuple[Item, LeadBrief]]:
        results = []
        seen_companies = set()
        for item in items[:25]:
            brief = self.evaluate_item(item)
            if brief:
                comp_key = brief.company_name.lower().strip()
                if comp_key not in seen_companies:
                    seen_companies.add(comp_key)
                    results.append((item, brief))
        return sorted(results, key=lambda x: x[1].score, reverse=True)
