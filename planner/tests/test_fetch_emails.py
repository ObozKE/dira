#!/usr/bin/env python3
"""
test_fetch_emails.py - Unit tests for fetch_emails.py using mocks (no live credentials needed).
"""

import email
import email.message
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add parent directory to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))
from fetch_emails import (
    clean_html_snippet,
    extract_body_snippet,
    fetch_emails_from_server,
    is_promotional_or_bulk,
    parse_rfc822_message,
)


class TestFetchEmails(unittest.TestCase):
    def test_clean_html_snippet(self):
        raw_html = "<p>Hello <b>World</b>! &amp; welcome to the team.<br>Let's talk tomorrow.</p>"
        cleaned = clean_html_snippet(raw_html)
        self.assertEqual(cleaned, "Hello World ! & welcome to the team. Let's talk tomorrow.")

    def test_bulk_filtering_headers(self):
        # 1. List-Unsubscribe
        msg = email.message.EmailMessage()
        msg["From"] = "Updates <updates@partner.com>"
        msg["Subject"] = "Important weekly update"
        msg["List-Unsubscribe"] = "<mailto:unsub@partner.com>"
        self.assertTrue(is_promotional_or_bulk(msg, msg["From"], msg["Subject"]))

        # 2. Precedence bulk
        msg2 = email.message.EmailMessage()
        msg2["From"] = "Alerts <alerts@somewhere.com>"
        msg2["Subject"] = "System Report"
        msg2["Precedence"] = "bulk"
        self.assertTrue(is_promotional_or_bulk(msg2, msg2["From"], msg2["Subject"]))

        # 3. Auto-Submitted
        msg3 = email.message.EmailMessage()
        msg3["From"] = "Robot <bot@service.com>"
        msg3["Subject"] = "Status summary"
        msg3["Auto-Submitted"] = "auto-generated"
        self.assertTrue(is_promotional_or_bulk(msg3, msg3["From"], msg3["Subject"]))

    def test_bulk_filtering_senders(self):
        msg = email.message.EmailMessage()
        msg["Subject"] = "Your monthly statement"
        self.assertTrue(is_promotional_or_bulk(msg, "no-reply@bank.com", msg["Subject"]))
        self.assertTrue(is_promotional_or_bulk(msg, "marketing@retailer.com", msg["Subject"]))
        self.assertTrue(is_promotional_or_bulk(msg, "newsletter@techblog.com", msg["Subject"]))

        # Genuine human sender
        self.assertFalse(is_promotional_or_bulk(msg, "Sarah Jenkins <sarah@clientcorp.com>", msg["Subject"]))

    def test_bulk_filtering_subject(self):
        msg = email.message.EmailMessage()
        self.assertTrue(is_promotional_or_bulk(msg, "Store <shop@store.com>", "Special Black Friday 40% off sale!"))
        self.assertFalse(is_promotional_or_bulk(msg, "Store <shop@store.com>", "Purchase receipt for Order #49281"))

    def test_parse_rfc822_message_actionable(self):
        raw = (
            b"From: Alice Client <alice@clientcorp.com>\r\n"
            b"To: me@example.com\r\n"
            b"Subject: Urgent: Invoice #1042 review and approval\r\n"
            b"Date: Sun, 22 Nov 2026 14:30:00 +0300\r\n"
            b"Content-Type: text/plain; charset=utf-8\r\n"
            b"\r\n"
            b"Hi, please check the attached revised figures for invoice #1042 so we can disburse payment by Tuesday.\r\n"
        )
        parsed = parse_rfc822_message(raw, msg_id="101")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["id"], "101")
        self.assertIn("Alice Client", parsed["sender"])
        self.assertEqual(parsed["subject"], "Urgent: Invoice #1042 review and approval")
        self.assertIn("invoice #1042", parsed["snippet"])

    def test_parse_rfc822_message_bulk_rejected(self):
        raw = (
            b"From: newsletter@deals.com\r\n"
            b"To: me@example.com\r\n"
            b"Subject: Massive Weekend Discount Inside!\r\n"
            b"List-Unsubscribe: <https://deals.com/unsub>\r\n"
            b"Content-Type: text/plain\r\n"
            b"\r\n"
            b"Click here to save big on gadgets today!\r\n"
        )
        parsed = parse_rfc822_message(raw, msg_id="102")
        self.assertIsNone(parsed)

    @patch("imaplib.IMAP4_SSL")
    def test_fetch_emails_from_server_strict_readonly(self, mock_imap_cls):
        mock_client = MagicMock()
        mock_imap_cls.return_value = mock_client

        # Mock select returning OK
        mock_client.select.return_value = ("OK", [b"1"])
        # Mock search returning message ID "1"
        mock_client.search.return_value = ("OK", [b"1"])

        raw_email = (
            b"From: Bob Manager <bob@company.com>\r\n"
            b"Subject: Project milestone check-in\r\n"
            b"Date: Sun, 22 Nov 2026 10:00:00 +0300\r\n"
            b"Content-Type: text/plain\r\n"
            b"\r\n"
            b"Can we sync on the Q4 roadmap today at 3 PM?\r\n"
        )
        mock_client.fetch.return_value = ("OK", [(b"1 (BODY.PEEK[])", raw_email)])

        result = fetch_emails_from_server(
            host="imap.mock.com",
            port=993,
            user="user@mock.com",
            password="secretpassword",
            hours=24,
            limit=10,
        )

        # CRITICAL VERIFICATION: mailbox.select MUST be called with readonly=True
        mock_client.select.assert_called_once_with("INBOX", readonly=True)

        # Verify no destructive or flag-modifying commands were called
        self.assertFalse(mock_client.store.called)
        self.assertFalse(mock_client.expunge.called)

        # Verify parsed results
        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(result["emails"]), 1)
        self.assertEqual(result["emails"][0]["sender"], "Bob Manager <bob@company.com>")
        self.assertIn("Project milestone check-in", result["emails"][0]["subject"])


if __name__ == "__main__":
    unittest.main()
