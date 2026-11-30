#!/usr/bin/env python3
"""
test_fetch_emails.py - Unit tests for fetch_emails.py using mocks (no live credentials needed).
"""

import email
import email.message
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add parent directory to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))
from fetch_emails import (
    clean_html_snippet,
    extract_body_snippet,
    fetch_emails_from_all_accounts,
    fetch_emails_from_server,
    get_configured_accounts,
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
        self.assertTrue(is_promotional_or_bulk(msg, "do-not-reply@service.com", msg["Subject"]))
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

        mock_client.select.return_value = ("OK", [b"1"])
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

    def test_get_configured_accounts_discovery(self):
        # Test environment parsing with multiple accounts
        test_env = {
            "IMAP_USER": "personal@gmail.com",
            "IMAP_APP_PASSWORD": "pass-personal",
            "IMAP_ACCOUNT_NAME": "Personal",
            "IMAP_USER_2": "work@company.com",
            "IMAP_APP_PASSWORD_2": "pass-work",
            "IMAP_ACCOUNT_NAME_2": "Work Corp",
            "IMAP_USER_CLIENT": "client@domain.com",
            "IMAP_APP_PASSWORD_CLIENT": "pass-client",
            "IMAP_ACCOUNT_NAME_CLIENT": "Client Services",
        }
        with patch.dict(os.environ, test_env, clear=True):
            accounts = get_configured_accounts()
            self.assertEqual(len(accounts), 3)
            names = [a["name"] for a in accounts]
            self.assertIn("Personal", names)
            self.assertIn("Work Corp", names)
            self.assertIn("Client Services", names)

    def test_get_configured_accounts_json(self):
        json_data = (
            '[{"name": "School", "user": "student@uni.edu", "password": "pwd", "host": "imap.uni.edu", "port": 993},'
            ' {"name": "Freelance", "user": "dev@freelance.org", "password": "pwd"}]'
        )
        with patch.dict(os.environ, {"IMAP_ACCOUNTS_JSON": json_data}, clear=True):
            accounts = get_configured_accounts()
            self.assertEqual(len(accounts), 2)
            self.assertEqual(accounts[0]["name"], "School")
            self.assertEqual(accounts[0]["host"], "imap.uni.edu")
            self.assertEqual(accounts[1]["name"], "Freelance")
            self.assertEqual(accounts[1]["host"], "imap.gmail.com")

    @patch("fetch_emails.fetch_emails_from_server")
    def test_fetch_emails_from_all_accounts_multi(self, mock_fetch):
        # Mock responses from two accounts
        mock_fetch.side_effect = [
            {
                "status": "ok",
                "total_scanned": 10,
                "filtered_bulk_count": 8,
                "emails": [
                    {
                        "id": "1",
                        "sender": "Alice <alice@work.com>",
                        "subject": "Work Invoice",
                        "date": "2026-11-30 10:00",
                        "snippet": "Please process payment",
                    }
                ],
            },
            {
                "status": "ok",
                "total_scanned": 15,
                "filtered_bulk_count": 13,
                "emails": [
                    {
                        "id": "2",
                        "sender": "Bob <bob@personal.com>",
                        "subject": "Apartment Lease",
                        "date": "2026-11-30 12:00",
                        "snippet": "Countersigned copy attached",
                    }
                ],
            },
        ]

        accounts = [
            {"name": "Work", "user": "me@work.com", "password": "p1", "host": "imap.gmail.com", "port": 993},
            {"name": "Personal", "user": "me@gmail.com", "password": "p2", "host": "imap.gmail.com", "port": 993},
        ]

        res = fetch_emails_from_all_accounts(accounts=accounts, hours=24, limit=10)

        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["accounts_scanned"], 2)
        self.assertEqual(res["total_scanned"], 25)
        self.assertEqual(res["actionable_count"], 2)
        # Check that account name is stamped onto each email
        email_accounts = [em["account"] for em in res["emails"]]
        self.assertIn("Work", email_accounts)
        self.assertIn("Personal", email_accounts)

    @patch("fetch_emails.fetch_emails_from_server")
    def test_fetch_emails_fault_tolerance(self, mock_fetch):
        # One account succeeds, one fails auth
        mock_fetch.side_effect = [
            {
                "status": "error",
                "message": "Authentication failed",
                "emails": [],
            },
            {
                "status": "ok",
                "total_scanned": 5,
                "filtered_bulk_count": 4,
                "emails": [
                    {
                        "id": "1",
                        "sender": "Boss <boss@corp.com>",
                        "subject": "Urgent update",
                        "date": "2026-11-30 09:00",
                        "snippet": "Need quick update",
                    }
                ],
            },
        ]

        accounts = [
            {"name": "BrokenAccount", "user": "bad@fail.com", "password": "bad", "host": "imap.fail.com", "port": 993},
            {"name": "GoodAccount", "user": "good@pass.com", "password": "ok", "host": "imap.pass.com", "port": 993},
        ]

        res = fetch_emails_from_all_accounts(accounts=accounts, hours=24)
        # Good account still delivers emails even if the other failed!
        self.assertEqual(len(res["emails"]), 1)
        self.assertEqual(res["emails"][0]["account"], "GoodAccount")
        self.assertEqual(len(res["account_errors"]), 1)
        self.assertEqual(res["account_errors"][0]["account"], "BrokenAccount")


if __name__ == "__main__":
    unittest.main()
