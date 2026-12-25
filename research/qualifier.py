"""VP of Growth & AI Chief of Staff Qualifier for Lucknow Corporate Leads (Early-Stage Growth Mode)."""

from __future__ import annotations
import logging
from pydantic import BaseModel, Field
from leadradar.models import Item
from core.llm import LLM

log = logging.getLogger("leadradar")

class LeadBrief(BaseModel):
    company_name: str = Field(description="Extracted business/company name, or 'Unknown'")
    is_valid_lucknow_b2b: bool = Field(description="True if this is any private business, startup, agency, or corporate office in Lucknow (even small 5k-10k budget events), False only for govt tenders, banks, colleges, job seekers, or rival event planners")
    score: int = Field(..., ge=1, le=10, description="Potential fit score 1-10 (4+ = valid Lucknow business worth connecting with)")
    trigger_summary: str = Field(description="Short 1-line summary of the Lucknow company, milestone, or event opportunity")
    package_recommendation: str = Field(description="Best matching Riwaazo option (e.g. Custom small team celebration, Pilot half-day, Boardroom day, or Offsite)")
    outreach_opener: str = Field(description="3-sentence warm, conversational DM/WhatsApp opener referencing their Lucknow company/news and how Riwaazo handles end-to-end corporate events with GST billing")

class Qualifier:
    def __init__(self, config: dict):
        self.config = config
        self.llm = LLM()

    def is_noise(self, text: str, title: str, url: str) -> bool:
        """Blocks only obvious non-buyers: govt, banks, colleges, job boards, and rival planners."""
        noise_keywords = [
            "government", "govt", "ministry", "tender", "sarkari",
            "event planner", "event management", "wedding planner", "banquet hall",
            "job opening", "vacancy", "university", "college"
        ]
        combined = f"{text} {title} {url}".lower()
        if "/jobs/" in url.lower():
            return True
        return any(keyword in combined for keyword in noise_keywords)

    def evaluate_item(self, item: Item) -> LeadBrief | None:
        """Accepts any valid Lucknow business/startup with potential for small or large corporate events."""
        if self.is_noise(item.text, item.title, item.url):
            return None

        system_prompt = (
            "You are the VP of Growth & AI Chief of Staff for Riwaazo Celebrations Private Limited in Lucknow, India. "
            "We are in our early-stage growth phase in Lucknow (Gomti Nagar, Vibhuti Khand, Hazratganj, Shaheed Path, Indira Nagar, Aliganj) "
            "and welcome EVERY size of corporate event—even small 5k-10k INR office lunches, team celebrations, founder meetups, or pilot half-days, "
            "up to full offsites and launches—with single-contract GST execution.\n\n"
            "Rules:\n"
            "- Set is_valid_lucknow_b2b = True for ANY real private business, startup, IT firm, clinic, or corporate office in Lucknow that could ever host a team celebration, milestone party, client meet, or offsite. "
            "Reject only government offices, public banks, colleges/schools, individual job seekers, and competing event planners.\n"
            "- Be generous with scoring (score 5-10 for any genuine Lucknow business or startup, even if they didn't explicitly post 'looking for event planner').\n"
            "- Write a friendly, low-pressure 3-sentence DM/WhatsApp opener congratulating or referencing their Lucknow presence/update and offering hassle-free event & celebration execution with GST billing."
        )
        user_prompt = f"Title: {item.title}\nURL: {item.url}\nSnippet: {item.text}\nSource: {item.source}"

        try:
            brief = self.llm.parse(system=system_prompt, user=user_prompt, schema=LeadBrief)
            if brief.is_valid_lucknow_b2b and brief.score >= 4:
                return brief
        except Exception as e:
            log.warning(f"LLM evaluation skipped for {item.url}: {e}")
        return None

    def filter_and_score(self, items: list[Item]) -> list[tuple[Item, LeadBrief]]:
        results = []
        for item in items[:25]:
            brief = self.evaluate_item(item)
            if brief:
                results.append((item, brief))
        return sorted(results, key=lambda x: x[1].score, reverse=True)
