"""Stage 1 RexOIs tests: sourced contacts, score gate, Gemini-first, retry queue."""

import os
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

# core/llm.py imports openai at module level; stub it so tests run without the package.
if "openai" not in sys.modules:
    try:
        import openai  # noqa: F401
    except ImportError:
        sys.modules["openai"] = types.SimpleNamespace(OpenAI=object)

from core import llm as core_llm
from delivery import sheets_client, telegram_client
from leadradar.models import Item
from research import contact_queue, researcher


class Brief:
    def __init__(self, company="Taj Mahal Lucknow", score=8):
        self.company_name = company
        self.score = score
        self.trigger_summary = "Five-star Lucknow hotel hosting corporate events"
        self.package_recommendation = "Custom celebration"
        self.outreach_opener = "Namaste, we work with Lucknow corporate teams."


class FakeModels:
    def __init__(self, ids):
        self.data = [type("M", (), {"id": m})() for m in ids]


class FakeClient:
    def __init__(self, ids):
        self.models = type("Models", (), {"list": lambda self: FakeModels(ids)})()


class Stage1RexOIsTests(unittest.TestCase):
    def test_gemini_first_groq_backup(self):
        clients = {
            core_llm.GEMINI_BASE: FakeClient(["models/gemini-flash-lite-latest"]),
            core_llm.GROQ_BASE: FakeClient(["llama-3.1-8b-instant"]),
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "g", "GROQ_API_KEY": "q"}), patch(
            "core.llm.openai.OpenAI", side_effect=lambda api_key, base_url: clients[base_url]
        ):
            engine = core_llm.LLM()
        self.assertEqual([p[0] for p in engine.providers], ["gemini", "groq"])
        self.assertEqual(engine.providers[0][2], "gemini-flash-lite-latest")
        self.assertEqual(engine.groq_delay, 18.0)

    def test_extract_contacts_sourced_and_labeled(self):
        page = """<html><body>
        <p>Lucknow Office: Vipin Khand, Lucknow 226010 | +91 522 671 1000</p>
        <p>bookmahal.lucknow@tajhotels.com</p>
        <p>Head Office: +91 22 6665 1000, info@company.in</p>
        <script>var fake = "9999999999 scam@example.com";</script>
        </body></html>"""
        url = "https://www.tajhotels.com/en-in/hotels/taj-mahal-lucknow"
        records = researcher.extract_contacts(page, url)
        phones = [r for r in records if r["type"] == "phone"]
        emails = [r for r in records if r["type"] == "email"]
        self.assertTrue(any(r["value"] == "0522-6711000" and r["label"] == "Lucknow" and r["source_page"] == url for r in phones))
        self.assertTrue(any(r["value"] == "022-66651000" and r["label"] == "head office" for r in phones))
        self.assertTrue(any(r["value"] == "bookmahal.lucknow@tajhotels.com" and r["label"] == "Lucknow" for r in emails))
        self.assertNotIn("scam@example.com", [r["value"] for r in emails])
        self.assertNotIn("9999999999", [r["value"] for r in phones])
        self.assertEqual(researcher._pick_contact(records, "phone")["label"], "Lucknow")
        self.assertEqual(researcher._pick_contact(records, "email")["value"], "bookmahal.lucknow@tajhotels.com")

    def test_government_and_directory_domains_not_official(self):
        self.assertFalse(researcher._is_official_candidate("https://www.tajmahal.gov.in/", "Taj Mahal Lucknow"))
        self.assertFalse(researcher._is_official_candidate("https://tajmahal.hotellucknow.net/", "Taj Mahal Lucknow"))
        self.assertTrue(researcher._is_official_candidate("https://www.tajhotels.com/en-in/hotels/taj-mahal-lucknow", "Taj Mahal Lucknow"))
        self.assertTrue(researcher._is_official_candidate("https://www.kogta.in/", "Kogta Financial"))

    def test_no_fabricated_decision_maker(self):
        page = "<html><body><h1>Contact Us</h1><p>Lucknow office</p></body></html>"
        self.assertEqual(researcher.extract_decision_maker(page, "https://example.in/contact", "Example Co"), "not found")

    def test_decision_maker_with_direct_profile_and_page(self):
        page = """<html><body>
        <p>Ansh Verma — Managing Director, Lucknow</p>
        <a href="https://www.linkedin.com/in/ansh-verma-12345">LinkedIn</a>
        </body></html>"""
        dm = researcher.extract_decision_maker(page, "https://example.in/team", "Example Co")
        self.assertEqual(dm["name"], "Ansh Verma")
        self.assertEqual(dm["profile_url"], "https://www.linkedin.com/in/ansh-verma-12345")
        self.assertEqual(dm["source_page"], "https://example.in/team")

    def test_message_includes_required_fields_and_contact_pages(self):
        entry = {
            "brief": Brief(score=8),
            "item": Item(source="web:linkedin", url="https://linkedin.com/posts/123", title="Lucknow event"),
            "research": {
                "platform": "LinkedIn",
                "decision_maker": {
                    "name": "Vipin Singh", "role": "General Manager",
                    "profile_url": "https://www.linkedin.com/in/vipin-singh",
                    "source_page": "https://www.tajhotels.com/team",
                },
                "phones": [{"value": "+91 522 671 1000", "label": "Lucknow", "source_page": "https://www.tajhotels.com/en-in/hotels/taj-mahal-lucknow", "origin": "official", "sales_ok": True}],
                "emails": [{"value": "bookmahal.lucknow@tajhotels.com", "label": "Lucknow", "source_page": "https://www.tajhotels.com/en-in/hotels/taj-mahal-lucknow", "origin": "official", "sales_ok": True}],
                "address": "not found",
                "website": "https://www.tajhotels.com/",
                "contact_form": "https://www.tajhotels.com/contact",
                "next_steps": ["Address: not found — check official contact page."],
                "search_status": "ok",
            },
        }
        msg = telegram_client.format_lead_message(entry)
        self.assertIn("Score: 8/10", msg)
        self.assertIn("Platform: LinkedIn", msg)
        self.assertIn("Source: https://linkedin.com/posts/123", msg)
        self.assertIn("Profile: https://www.linkedin.com/in/vipin-singh", msg)
        self.assertIn("+91 522 671 1000 [Lucknow] [VERIFIED] (page: https://www.tajhotels.com/en-in/hotels/taj-mahal-lucknow)", msg)
        self.assertIn("bookmahal.lucknow@tajhotels.com [Lucknow] [VERIFIED] (page: https://www.tajhotels.com/en-in/hotels/taj-mahal-lucknow)", msg)
        self.assertIn("Suggested opener:", msg)
        self.assertIn("Address: not found", msg)
        self.assertIn("Next step:", msg)
        self.assertNotIn("needs contact", msg)

    def test_score_below_five_is_blocked(self):
        entry = {"brief": Brief(score=4), "item": Item(source="web", url="https://a.in", title="t"), "research": {}}
        with self.assertRaises(ValueError):
            telegram_client.format_lead_message(entry)

    def test_score_five_is_allowed(self):
        entry = {"brief": Brief(score=5), "item": Item(source="web", url="https://a.in", title="t"), "research": {"phones": [{"value": "+91 9999999998", "label": "Lucknow", "source_page": "https://a.in", "origin": "official", "sales_ok": True}], "emails": []}}
        msg = telegram_client.format_lead_message(entry)
        self.assertIn("Score: 5/10", msg)

    def test_needs_contact_tag_and_leads_bot_sender(self):
        entry = {
            "brief": Brief(score=9),
            "item": Item(source="web", url="https://a.in", title="t"),
            "research": {"platform": "Website", "next_steps": ["Phone: not found — check official contact page."]},
        }
        with patch("delivery.telegram_client._send_telegram") as send:
            text = telegram_client.send_lead_message(entry)
        send.assert_called_once_with("TELEGRAM_BOT_TOKEN", text)
        self.assertIn("needs contact", text)
        self.assertIn("Phone: not found", text)

    def test_sheets_update_in_place_payload(self):
        with patch.dict(os.environ, {"SHEET_WEBHOOK_URL": "https://sheet.example/exec", "SHEET_SECRET": "s"}), patch(
            "delivery.sheets_client.requests.post"
        ) as post:
            post.return_value.json.return_value = {"ok": True, "row": 4}
            out = sheets_client.update_lead_in_place("Taj Mahal Lucknow", {"phone": "+91 522 671 1000"})
        self.assertTrue(out["ok"])
        self.assertEqual(post.call_args.kwargs["json"]["action"], "update_lead")
        self.assertEqual(post.call_args.kwargs["json"]["data"]["company_name"], "Taj Mahal Lucknow")

    def test_retry_queue_dedupes(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "queue.json"
            self.assertTrue(contact_queue.enqueue("Kogta Financial", "blocked: rate limit", "https://a.in", path))
            self.assertFalse(contact_queue.enqueue("Kogta Financial", "blocked again", "https://a.in", path))
            self.assertEqual(len(contact_queue.load_queue(path)), 1)
            self.assertTrue(contact_queue.remove("Kogta Financial", path))
            self.assertEqual(contact_queue.load_queue(path), [])

    def test_blocked_search_queues_and_never_invents(self):
        item = Item(source="web:linkedin", url="https://linkedin.com/posts/abc", title="Kogta Financial Lucknow")
        with tempfile.TemporaryDirectory() as d:
            queue_path = Path(d) / "queue.json"
            with patch("research.researcher.QUEUE_PATH", queue_path), patch(
                "research.researcher._search", return_value=([], "DDGSException: No results found.")
            ), patch("research.researcher._fetch", return_value=("", "blocked")):
                res = researcher.research_lead(item, "Kogta Financial", score=8)
            self.assertTrue(str(res["search_status"]).startswith("blocked"))
            self.assertEqual(res["phone"], "not found")
            self.assertEqual(res["email"], "not found")
            self.assertEqual(res["decision_maker"], "not found")
            self.assertEqual(len(contact_queue.load_queue(queue_path)), 1)

    def test_indian_phone_normalization_shalimar_0522_bug(self):
        # Real Lucknow landline must not become a US +1 number.
        self.assertEqual(researcher._clean_phone("0522 4030444", default_region="IN"), "0522-4030444")
        self.assertEqual(researcher._clean_phone("+91 522 4030444", default_region="IN"), "0522-4030444")
        self.assertEqual(researcher._clean_phone("tel:+91-522-4030444"), "0522-4030444")
        self.assertEqual(researcher._clean_phone("+1 5224030444"), "")  # bogus US parse must be rejected
        self.assertEqual(researcher._clean_phone("8899116767"), "+91 8899116767")
        # STD/landline/toll-free formatting
        self.assertEqual(researcher._clean_phone("011 26444812"), "011-26444812")
        self.assertEqual(researcher._clean_phone("+91 141 6767000"), "0141-6767000")
        self.assertEqual(researcher._clean_phone("1800 208 8900"), "1800-208-8900")
        # Toll-free numbers never take +91
        self.assertEqual(researcher._clean_phone("+91 1800200111"), "1800-200-111")
        self.assertEqual(researcher._clean_phone("1800200111"), "1800-200-111")
        self.assertEqual(researcher._clean_phone("+91-1800-200-111"), "1800-200-111")

    def test_excludes_non_sales_and_other_org_contacts(self):
        page = '''<html><body>
        <a href="mailto:complaints@kogta.in">complaints</a>
        <a href="mailto:grievance@company.in">grievance</a>
        <a href="mailto:nodal.officer@company.in">nodal</a>
        <a href="mailto:careers@company.in">careers</a>
        <a href="mailto:legal@company.in">legal</a>
        <a href="mailto:noreply@company.in">noreply</a>
        <a href="mailto:shalimaroneworld@cmseducation.org">other org</a>
        <a href="mailto:sales@shalimar.org">sales</a>
        <p>Lucknow office: +91 522 4030444</p>
        </body></html>'''
        contacts = researcher.extract_contacts(page, "https://shalimar-oneworld.com/contact", origin="official", company="Shalimar OneWorld")
        emails = [c["value"] for c in contacts if c["type"] == "email"]
        self.assertIn("sales@shalimar.org", emails)
        self.assertNotIn("complaints@kogta.in", emails)  # different org
        self.assertNotIn("shalimaroneworld@cmseducation.org", emails)  # other org
        self.assertNotIn("grievance@company.in", emails)
        self.assertNotIn("nodal.officer@company.in", emails)
        self.assertNotIn("careers@company.in", emails)
        self.assertNotIn("legal@company.in", emails)
        self.assertNotIn("noreply@company.in", emails)

    def test_official_first_and_directory_marked_unverified(self):
        official = {"type":"email","value":"info@lulu.in","label":"Lucknow","source_page":"https://www.lucknow.lulumall.in/contact-us/","origin":"official","verified":True,"sales_ok":True}
        directory = {"type":"email","value":"mall@directory.in","label":"Lucknow","source_page":"https://directory.example/lulu","origin":"public","verified":False,"sales_ok":True}
        picked = researcher._pick_contact([directory, official], "email")
        self.assertEqual(picked["value"], "info@lulu.in")
        all_em = researcher._all_contacts([directory, official], "email")
        self.assertEqual([e["value"] for e in all_em], ["info@lulu.in", "mall@directory.in"])
        self.assertFalse(all_em[1]["verified"])

    def test_old_linkedin_activity_is_stale(self):
        from research.qualifier import Qualifier
        import yaml
        config = yaml.safe_load(open(r"C:\Users\RAJ11\OneDrive\Desktop\Riwaazo\config\config.yaml", encoding="utf-8"))
        q = Qualifier.__new__(Qualifier)
        q.max_age_days = int(config.get("search_limits", {}).get("max_age_days", 45))
        item = Item(source="web:linkedin", url="https://www.linkedin.com/posts/kogtafinancial_new-regional-office-branch-office-inauguration-activity-7227264070687633408-_kyr", title="Old Kogta post")
        self.assertTrue(q.is_stale(item))

    def test_tel_and_jsonld_extraction(self):
        page = '''<html><head>
        <script type="application/ld+json">{"@type":"LocalBusiness","telephone":"+91-522-3539001","email":"helpdesklucknow@lulumall.in"}</script>
        </head><body>
        <a href="tel:+915223539001">Call</a>
        <a href="mailto:HelpDeskLucknow@lulumall.in">Mail</a>
        </body></html>'''
        contacts = researcher.extract_contacts(page, "https://www.lucknow.lulumall.in/contact-us/", origin="official", company="Lulu Mall Lucknow")
        phones = [c["value"] for c in contacts if c["type"] == "phone"]
        emails = [c["value"] for c in contacts if c["type"] == "email"]
        self.assertTrue(any("5223539001" in re.sub(r"\D","",p) for p in phones))
        self.assertIn("helpdesklucknow@lulumall.in", emails)
        self.assertTrue(all(c["verified"] is True for c in contacts))



if __name__ == "__main__":
    unittest.main(verbosity=2)
