"""Stage 1 tests for Riwaazo Boss (read-only, no real network calls)."""

import os
import unittest
from unittest.mock import patch

from boss.minimal_data import ALLOWED_FIELDS, build_summary_prompt, minimal_lead
from boss.run_stage1 import classify_intent, format_report, stage1
from boss.telegram_out import send_telegram

SAMPLE_LEADS = [
    {
        "company_name": "Taj Hotel Lucknow",
        "trigger_summary": "Hosting a 400-guest corporate annual day in Gomti Nagar",
        "package": "Custom celebration",
        "status": "APPROVED",
        "email": "private@client.example",
        "phone": "9876543210",
        "body": "CONFIDENTIAL PITCH BODY",
        "dm_copy": "CONFIDENTIAL DM",
        "payment_amount": "500000",
        "url": "https://example.com/taj-lucknow-event",
    },
    {
        "company_name": "HDFC Bank Lucknow",
        "trigger_summary": "Vibhuti Khand branch team annual day",
        "package": "Team/Boardroom day",
        "status": "APPROVED",
        "email": "bank@client.example",
        "phone": "9123456789",
    },
]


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

    def test_minimal_data_strips_confidential_fields(self):
        safe = minimal_lead(SAMPLE_LEADS[0])
        self.assertEqual(set(safe), set(ALLOWED_FIELDS) | {"source_url"})
        serialized = str(safe)
        for secret_text in ("private@client.example", "9876543210", "CONFIDENTIAL", "500000"):
            self.assertNotIn(secret_text, serialized)
        system, user = build_summary_prompt(SAMPLE_LEADS)
        for secret_text in ("private@client.example", "bank@client.example", "9876543210", "CONFIDENTIAL"):
            self.assertNotIn(secret_text, system + user)
        self.assertIn("Taj Hotel Lucknow", user)

    def test_stage1_show_leads_reports_with_sources(self):
        sent = []
        outcome = stage1(
            "लीड दिखाओ",
            fetcher=lambda: SAMPLE_LEADS,
            llm_summary=lambda leads: "Two approved Lucknow prospects are ready for review.",
            sender=sent.append,
        )
        self.assertEqual(outcome["intent"], "show_leads")
        self.assertEqual(outcome["leads_count"], 2)
        self.assertTrue(outcome["sent"])
        self.assertEqual(len(sent), 1)
        report = sent[0]
        self.assertIn("Taj Hotel Lucknow", report)
        self.assertIn("HDFC Bank Lucknow", report)
        self.assertIn("https://example.com/taj-lucknow-event", report)
        self.assertIn("No messages were sent outside this chat", report)
        self.assertNotIn("CONFIDENTIAL", report)

    def test_stage1_llm_failure_is_honest_and_still_shows_leads(self):
        sent = []

        def broken_llm(leads):
            raise RuntimeError("provider rate limited")

        outcome = stage1(
            "show leads",
            fetcher=lambda: SAMPLE_LEADS,
            llm_summary=broken_llm,
            sender=sent.append,
        )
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

    def test_stage1_unknown_intent_is_never_a_dead_end(self):
        sent = []
        outcome = stage1("make a website", fetcher=lambda: SAMPLE_LEADS, sender=sent.append)
        self.assertEqual(outcome["intent"], "unknown")
        self.assertIn("What was NOT done", sent[0])
        self.assertIn("What I need from you", sent[0])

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
