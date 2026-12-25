"""VP of Growth & AI Chief of Staff Qualifier for Lucknow Corporate Leads (Full Email + DM Copywriter)."""

from __future__ import annotations
import logging
from pydantic import BaseModel, Field
from leadradar.models import Item
from core.llm import LLM

log = logging.getLogger("leadradar")

class LeadBrief(BaseModel):
    company_name: str = Field(description="Extracted private company or business name in Lucknow")
    is_valid_lucknow_b2b: bool = Field(description="True for ANY private company, IT firm, startup, pharma, agency, coworking, or corporate office in Lucknow. False ONLY for govt departments, public banks, schools/colleges, or rival event/wedding planners.")
    score: int = Field(..., ge=1, le=10, description="Fit score 1-10 (give 5-10 to any real private business/company operating in Lucknow)")
    trigger_summary: str = Field(description="Clear 1-sentence plain-English explanation of who this Lucknow company is and why they are a good prospect")
    package_recommendation: str = Field(description="Best matching Riwaazo package (Pilot half-day, Team/Boardroom day, Offsite day, or Custom celebration)")
    email_subject: str = Field(description="Short, natural email subject line mentioning their Lucknow company/milestone")
    email_body: str = Field(description="4-sentence plain-English personalized email from Ansh at Riwaazo Celebrations referencing their Lucknow presence and single-contract GST execution")
    linkedin_dm: str = Field(description="3-sentence warm, conversational LinkedIn/WhatsApp DM referencing their Lucknow company")
    outreach_opener: str = Field(description="Same 3-sentence conversational DM/WhatsApp opener")

class Qualifier:
    def __init__(self, config: dict):
        self.config = config
        self.llm = LLM()

    def is_noise(self, text: str, title: str, url: str) -> bool:
        """Blocks only government offices, banks, schools/colleges, and competing event planners."""
        noise_keywords = [
            "government", "govt", "ministry", "tender", "sarkari",
            "event planner", "event management", "wedding planner", "banquet hall",
            "university", "college", "school", "public sector bank", "state bank"
        ]
        combined = f"{text} {title} {url}".lower()
        return any(keyword in combined for keyword in noise_keywords)

    def evaluate_item(self, item: Item) -> LeadBrief | None:
        if self.is_noise(item.text, item.title, item.url):
            return None

        system_prompt = (
            "You are the VP of Growth & AI Chief of Staff for Riwaazo Celebrations Private Limited in Lucknow, India.\n"
            "We organize corporate events in Lucknow (Gomti Nagar, Vibhuti Khand, Hazratganj, Shaheed Path, Indira Nagar) "
            "starting from small 5k-10k INR team lunches/celebrations up to full offsites and annual days, with single-contract GST billing.\n\n"
            "Your job:\n"
            "1. Extract the real private company name from the search result (even if discovered via hiring, coworking, office news, or social posts in Lucknow).\n"
            "2. Set is_valid_lucknow_b2b = True for ANY real private company, startup, IT firm, pharma company, or corporate office in Lucknow. "
            "Set False ONLY for government offices, banks, schools/colleges, or competing event planners.\n"
            "3. Score 5-10 for any real Lucknow business so our sales team can connect with them.\n"
            "4. Write a clear, plain-English 1-sentence 'trigger_summary' explaining who the company is and what they are doing in Lucknow.\n"
            "5. Write 'email_subject', a warm 4-sentence 'email_body' signed by Ansh (Riwaazo Celebrations, Lucknow), and a 3-sentence 'linkedin_dm' (and copy it to 'outreach_opener')."
        )
        user_prompt = f"Title: {item.title}\nURL: {item.url}\nSnippet: {item.text}"

        try:
            brief = self.llm.parse(system=system_prompt, user=user_prompt, schema=LeadBrief)
            if brief and brief.is_valid_lucknow_b2b and brief.company_name.lower() not in ("unknown", "", "none"):
                return brief
        except Exception as e:
            log.warning(f"LLM evaluation skipped for {item.url}: {e}")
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


