"""Stage 1 tests for Riwaazo Boss (read-only, no real network calls)."""

import os
import unittest
from unittest.mock import patch

from boss.intent import IntentDecision, classify_intent, resolve_intent
from boss.minimal_data import ALLOWED_FIELDS, build_summary_prompt, minimal_lead
from boss.run_stage1 import format_report, stage1
from boss.telegram_out import send_telegram
from delivery import sheets_client

SAMPLE_LEADS = [
    {
        "company_name": "Taj Hotel Lucknow",
        "trigger_summary": "Hosting a 400-guest corporate annual day in Gomti Nagar",
        "package": "Custom celebration",
        "status": "PENDING",
        "email": "private@client.example",
        "phone": "9876543210",
        "body": "CONFIDENTIAL PITCH BODY",
        "dm_copy": "CONFIDENTIAL DM",
        "payment_amount": "500000",
        "source_url": "https://example.com/taj-lucknow-event",
    },
    {
        "company_name": "HDFC Bank Lucknow",
        "trigger_summary": "Vibhuti Khand branch team annual day",
        "package": "Team/Boardroom day",
        "status": "SENT",
        "email": "bank@client.example",
        "phone": "9123456789",
        "source_url": "not found",
    },
    {
        "company_name": "Old Row Pharma",
        "trigger_summary": "Annual day in Indira Nagar",
        "package": "Pilot half-day",
        "status": "APPROVED",
        "source_url": "not found",
    },
]


class FakeLLM:
    def __init__(self, decision=None, error=None):
        self.decision = decision
        self.error = error
        self.calls = []

    def parse(self, system, user, schema):
        self.calls.append((system, user, schema))
        if self.error:
            raise self.error
        return self.decision


class BossStage1Tests(unittest.TestCase):
    def test_intent_english_hindi_and_unknown(self):
        self.assertEqual(classify_intent("show leads"), "show_leads")
        self.assertEqual(classify_intent("लीड दिखाओ"), "show_leads")
        self.assertEqual(classify_intent("batao kaun hai"), "show_leads")
        self.assertEqual(classify_intent("/help"), "help")
        self.assertEqual(classify_intent("book a vendor for Friday"), "approval_required")
        self.assertEqual(classify_intent("send emails to all prospects"), "approval_required")
        self.assertEqual(classify_intent("make a website"), "unknown")
        self.assertEqual(classify_intent("   "), "empty")

    def test_llm_intent_with_simple_fallback_and_approval_guard(self):
        fake = FakeLLM(decision=IntentDecision(intent="show_leads"))
        self.assertEqual(resolve_intent("mujhe lucknow ke latest leads dikha do", llm=fake), ("show_leads", "llm"))
        self.assertEqual(len(fake.calls), 1)

        # Simple commands work without any LLM call
        fake2 = FakeLLM(error=RuntimeError("no keys"))
        self.assertEqual(resolve_intent("show leads", llm=fake2), ("show_leads", "simple"))
        self.assertEqual(len(fake2.calls), 0)

        # Approval guard cannot be overridden by the LLM
        self.assertEqual(resolve_intent("send emails to all prospects", llm=fake), ("approval_required", "guard"))

        # Unusual wording with LLM down falls back honestly (unknown, not invented)
        self.assertEqual(resolve_intent("aap kya kar sakte hain", llm=fake2), ("unknown", "fallback"))

    def test_minimal_data_strips_confidential_fields(self):
        safe = minimal_lead(SAMPLE_LEADS[0])
        self.assertEqual(set(safe), set(ALLOWED_FIELDS) | {"source_url"})
        self.assertIn(safe["contact_status"], ("phone+email", "phone", "email", "missing"))
        serialized = str(safe)
        for secret_text in ("private@client.example", "9876543210", "CONFIDENTIAL", "500000"):
            self.assertNotIn(secret_text, serialized)
        system, user = build_summary_prompt(SAMPLE_LEADS)
        for secret_text in ("private@client.example", "bank@client.example", "9876543210", "CONFIDENTIAL"):
            self.assertNotIn(secret_text, system + user)
        self.assertIn("Taj Hotel Lucknow", user)

    def test_stage1_shows_all_statuses_and_not_found_sources(self):
        sent = []
        outcome = stage1(
            "mujhe lucknow ke latest leads dikha do",
            fetcher=lambda: SAMPLE_LEADS,
            llm_summary=lambda leads: "Three recent Lucknow prospects across all statuses.",
            sender=sent.append,
            intent_resolver=lambda text: resolve_intent(text, llm=FakeLLM(decision=IntentDecision(intent="show_leads"))),
        )
        self.assertEqual(outcome["intent"], "show_leads")
        self.assertEqual(outcome["intent_source"], "llm")
        self.assertEqual(outcome["leads_count"], 3)
        self.assertEqual(len(sent), 1)
        report = sent[0]
        self.assertIn("any status", report)
        self.assertIn("Status: PENDING", report)
        self.assertIn("Status: SENT", report)
        self.assertIn("Status: APPROVED", report)
        self.assertIn("Source: https://example.com/taj-lucknow-event", report)
        self.assertIn("Source: not found", report)
        self.assertIn("No messages were sent outside this chat", report)
        self.assertNotIn("CONFIDENTIAL", report)

    def test_stage1_llm_failure_is_honest_and_still_shows_leads(self):
        sent = []

        def broken_llm(leads):
            raise RuntimeError("provider rate limited")

        outcome = stage1("show leads", fetcher=lambda: SAMPLE_LEADS, llm_summary=broken_llm, sender=sent.append)
        self.assertTrue(outcome["sent"])
        self.assertIn("AI summary unavailable", sent[0])
        self.assertIn("Taj Hotel Lucknow", sent[0])
        self.assertIn("provider rate limited", sent[0])

    def test_stage1_sheet_failure_is_reported(self):
        sent = []

        def broken_sheet():
            raise RuntimeError("webhook unreachable")

        outcome = stage1("show leads", fetcher=broken_sheet, llm_summary=lambda leads: "x", sender=sent.append)
        self.assertEqual(outcome["leads_count"], 0)
        self.assertIn("Could not read Google Sheets", sent[0])
        self.assertIn("Nothing was changed or sent", sent[0])

    def test_stage1_unknown_and_approval_intents_are_never_dead_ends(self):
        sent_unknown = []
        stage1("make a website", fetcher=lambda: SAMPLE_LEADS, sender=sent_unknown.append)
        self.assertIn("What was NOT done", sent_unknown[0])
        self.assertIn("What I need from you", sent_unknown[0])

        sent_approval = []
        stage1("send emails to all prospects", fetcher=lambda: SAMPLE_LEADS, sender=sent_approval.append)
        self.assertIn("needs your explicit approval", sent_approval[0])
        self.assertIn("What was NOT done", sent_approval[0])

    def test_sheets_client_fetch_leads_uses_list_leads_action(self):
        with patch.dict(os.environ, {"SHEET_WEBHOOK_URL": "https://sheet.example/exec", "SHEET_SECRET": "dummy"}), patch(
            "delivery.sheets_client.requests.get"
        ) as get:
            get.return_value.json.return_value = SAMPLE_LEADS
            leads = sheets_client.fetch_leads(limit=20)
            self.assertEqual(len(leads), 3)
            self.assertIn("action=list_leads", get.call_args.args[0])
            self.assertIn("limit=20", get.call_args.args[0])

    def test_format_report_deterministic_without_headline(self):
        report = format_report(SAMPLE_LEADS, "")
        self.assertIn("1. Taj Hotel Lucknow", report)
        self.assertIn("2. HDFC Bank Lucknow", report)

    def test_sender_only_replies_to_chairperson(self):
        with patch.dict(os.environ, {"BOSS_BOT_TOKEN": "fake-token", "BOSS_CHAT_ID": "111"}), patch(
            "boss.telegram_out.requests.post"
        ) as post:
            self.assertFalse(send_telegram("hello", chat_id="999"))
            post.assert_not_called()
            self.assertTrue(send_telegram("hello", chat_id="111"))
            self.assertEqual(post.call_args.kwargs["json"]["chat_id"], "111")



    def test_research_company_updates_existing_row_in_place(self):
        from boss.run_stage1 import research_company_job
        sent = []
        updated = []
        fake_research = lambda row: {
            "decision_maker": "Anita (HR) - https://linkedin.com/in/anita",
            "phone": "+91 9876543210 (Lucknow, official, https://x.test/contact)",
            "email": "hr@tajhotels.com (Lucknow, official, https://x.test/contact)",
            "phones": [{"value": "+91 9876543210", "label": "Lucknow", "origin": "official", "source_page": "https://x.test/contact"}],
            "emails": [{"value": "hr@tajhotels.com", "label": "Lucknow", "origin": "official", "source_page": "https://x.test/contact"}],
            "source": "https://x.test/contact",
        }
        outcome = research_company_job(
            company="Taj Hotel Lucknow",
            fetcher=lambda: SAMPLE_LEADS,
            researcher_fn=fake_research,
            updater=lambda payload: updated.append(payload) or True,
            sender=sent.append,
        )
        self.assertTrue(outcome["updated"])
        self.assertEqual(len(updated), 1)
        self.assertEqual(updated[0]["company_name"], "Taj Hotel Lucknow")
        self.assertEqual(updated[0]["status"], "PENDING")  # preserved, no duplicate row
        self.assertIn("existing Sheet row in place", sent[0])
        self.assertIn("No messages were sent to prospects", sent[0])

    def test_research_company_not_found_is_honest(self):
        from boss.run_stage1 import research_company_job
        sent = []
        outcome = research_company_job(
            company="Missing Co",
            fetcher=lambda: SAMPLE_LEADS,
            researcher_fn=lambda row: (_ for _ in ()).throw(AssertionError("should not run")),
            updater=lambda payload: (_ for _ in ()).throw(AssertionError("should not update")),
            sender=sent.append,
        )
        self.assertFalse(outcome["updated"])
        self.assertIn("Could not find", sent[0])
        self.assertIn("Nothing was changed", sent[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
