"""Filters and scores potential leads based on Riwaazo criteria.
- Excludes banks, government, and event vendors.
- Prioritizes B2B, corporate offices, expansions, and funding events.
- Scores 1-10 based on signals.
"""

from __future__ import annotations
import logging
from pydantic import BaseModel, Field
from leadradar.models import Item

log = logging.getLogger("leadradar")

class LeadScore(BaseModel):
    score: int = Field(..., ge=1, le=10)
    reason: str
    package_recommendation: str

class Qualifier:
    def __init__(self, config: dict):
        self.config = config
        self.cities = config.get("company_profile", {}).get("cities", [])
        self.packages = config.get("company_profile", {}).get("packages", {})

    def is_noise(self, text: str, title: str) -> bool:
        """Filters out non-target organizations."""
        noise_keywords = [
            "bank", "banking", "government", "govt", "ministry", 
            "event planner", "event management", "venue", "hotel"
        ]
        combined = (text + " " + title).lower()
        return any(keyword in combined for keyword in noise_keywords)

    def calculate_score(self, item: Item) -> LeadScore:
        """Scores leads based on signal strength and business fit."""
        text = item.text.lower()
        title = item.title.lower()
        
        # Base score
        score = 5
        reasons = []

        # Signal prioritization
        if any(keyword in text for keyword in ["offsite", "annual day", "retreat"]):
            score += 3
            reasons.append("High-intent event signal")
        elif any(keyword in text for keyword in ["expansion", "branch opening", "funding"]):
            score += 2
            reasons.append("Corporate growth signal")
            
        # Geographic filter (bonus for city relevance)
        if any(city.lower() in text for city in self.cities):
            score += 1
            reasons.append("City-specific target")

        # Cap score
        final_score = min(score, 10)
        
        # Package mapping
        package = self.packages.get("custom", "Custom events")
        if "offsite" in text:
            package = self.packages.get("offsite", "Offsite day")
        elif "team" in text:
            package = self.packages.get("team", "Team/Boardroom day")
            
        return LeadScore(
            score=final_score,
            reason="; ".join(reasons) or "General corporate interest",
            package_recommendation=package
        )

    def filter_and_score(self, items: list[Item]) -> list[tuple[Item, LeadScore]]:
        """Processes a list of items and returns only scored, high-quality leads."""
        results = []
        for item in items:
            if self.is_noise(item.text, item.title):
                continue
            
            score_data = self.calculate_score(item)
            if score_data.score >= 5: # Threshold for keeping
                results.append((item, score_data))
        
        # Sort by score descending
        return sorted(results, key=lambda x: x[1].score, reverse=True)
