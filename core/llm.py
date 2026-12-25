"""VP of Growth & AI Chief of Staff Qualifier for Lucknow Corporate Leads."""

from __future__ import annotations
import logging
from pydantic import BaseModel, Field
from leadradar.models import Item
from core.llm import LLM

log = logging.getLogger("leadradar")

class LeadBrief(BaseModel):
    company_name: str = Field(description="Extracted B2B company name, or 'Unknown'")
    is_valid_lucknow_b2b: bool = Field(description="True only if B2B private company in Lucknow (30-500 staff), False for banks, govt, colleges, jobs, or event planners")
    score: int = Field(..., ge=1, le=10, description="Intent & fit score 1-10")
    trigger_summary: str = Field(description="Short 1-line summary of the Lucknow event/expansion trigger")
    package_recommendation: str = Field(description="Best matching Riwaazo package")
    outreach_opener: str = Field(description="3-sentence conversational DM/WhatsApp opener referencing their exact Lucknow trigger and Riwaazo's single-contract GST execution")

class Qualifier:
    def __init__(self, config: dict):
        self.config = config
        self.llm = LLM()

    def is_noise(self, text: str, title: str, url: str) -> bool:
        """Fast pre-filter to block jobs, banks, govt, colleges, and competing planners."""
        noise_keywords = [
            "bank", "banking", "government", "govt", "ministry", "tender",
            "event planner", "event management", "wedding planner", "banquet",
            "hiring", "vacancy", "job opening", "intern", "university", "college"
        ]
        combined = f"{text} {title} {url}".lower()
        if "/jobs/" in url.lower():
            return True
        return any(keyword in combined for keyword in noise_keywords)

    def evaluate_item(self, item: Item) -> LeadBrief | None:
        """Uses Groq/Gemini with fallback to qualify Lucknow B2B fit and draft outreach."""
        if self.is_noise(item.text, item.title, item.url):
            return None

        system_prompt = (
            "You are the VP of Growth & AI Chief of Staff for Riwaazo Celebrations Private Limited in Lucknow, India. "
            "Riwaazo offers corporate event management in Lucknow (Gomti Nagar, Vibhuti Khand, Hazratganj, Shaheed Path, Indira Nagar) "
            "with single-contract GST execution, itemised quotes in 48 hours, and milestone payments (40/40/20).\n"
            "Packages:\n"
            "1. Pilot half-day (30-40 guests, 4 hours, venue/in-office setup, food, 1 activity, host)\n"
            "2. Team or boardroom day (20-80 guests, full day, venue, AV, seating, meals, games)\n"
            "3. Offsite day (50-150 guests, day trip out of Lucknow, venue, coaches, food, on-site Riwaazo lead)\n"
            "4. Custom events (Product launches, conferences, annual days, brand activations)\n\n"
            "Rules:\n"
            "- Set is_valid_lucknow_b2b = True ONLY if this is a real private B2B company operating or expanding in Lucknow. "
            "Reject banks, government offices, schools/colleges, job seekers, and competing event agencies.\n"
            "- Score 7-10 only if there is a clear Lucknow corporate offsite, team outing, annual day, office launch, or expansion trigger.\n"
            "- Write a warm, non-salesy 3-sentence DM/WhatsApp opener mentioning their Lucknow trigger and single-contract GST execution."
        )
        user_prompt = f"Title: {item.title}\nURL: {item.url}\nSnippet: {item.text}\nSource: {item.source}"

        try:
            brief = self.llm.parse(system=system_prompt, user=user_prompt, schema=LeadBrief)
            if brief.is_valid_lucknow_b2b and brief.score >= 7:
                return brief
        except Exception as e:
            log.warning(f"LLM evaluation skipped for {item.url}: {e}")
        return None

    def filter_and_score(self, items: list[Item]) -> list[tuple[Item, LeadBrief]]:
        results = []
        for item in items[:20]:  # Cap raw items per run to keep execution fast & rate-limit safe
            brief = self.evaluate_item(item)
            if brief:
                results.append((item, brief))
        return sorted(results, key=lambda x: x[1].score, reverse=True)

