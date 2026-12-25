"""Filters and scores potential leads based on Riwaazo Lucknow criteria."""

from __future__ import annotations
import logging
from pydantic import BaseModel, Field
from core.models import Item

log = logging.getLogger("leadradar")

class LeadScore(BaseModel):
    score: int = Field(..., ge=1, le=10)
    reason: str
    package_recommendation: str
    company_name: str
    trigger_summary: str
    email_subject: str
    email_body: str
    linkedin_dm: str

class Qualifier:
    def __init__(self, config: dict):
        self.config = config
        self.cities = config.get("company_profile", {}).get("cities", ["Lucknow"])
        self.hubs = config.get("company_profile", {}).get("hub_locations", [])
        self.excluded = config.get("company_profile", {}).get("excluded_sectors", [])
        self.packages = config.get("company_profile", {}).get("packages", {})

    def is_noise(self, text: str, title: str) -> bool:
        """Filters out non-target organizations."""
        content = (text + " " + title).lower()
        
        # Absolute exclusions from config
        if any(kw in content for kw in self.excluded):
            return True
            
        # Geographic filter: Must contain Lucknow or a target hub
        if "lucknow" not in content and not any(hub.lower() in content for hub in self.hubs):
            return True
            
        return False

    def filter_and_score(self, items: list[Item]) -> list[tuple[Item, LeadScore]]:
        # This will be replaced by LLM logic in next steps, but keeping structure.
        return []
