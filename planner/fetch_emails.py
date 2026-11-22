#!/usr/bin/env python3
"""
fetch_emails.py - Read-Only Email Action Scanner for OpenClaw Telegram Planner.

Features:
  - Strict read-only IMAP connection: mailbox.select("INBOX", readonly=True)
  - Credentials loaded exclusively from environment or .env file.
  - Automatically filters promotional, marketing, and bulk newsletter emails.
  - Returns compact JSON with actionable items (sender, subject, date, snippet).
"""

import argparse
import datetime
import email
import email.message
import email.utils
from email.header import decode_header
import html
import imaplib
import json
import os
import re
import sys
from pathlib import Path


def load_env_file(env_path: Path = None):
    """Load key-value pairs from .env without external dependencies."""
    candidates = []
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend([
        Path(__file__).parent / ".env",
        Path.cwd() / ".env",
        Path.home() / ".openclaw" / "workspace" / "planner" / ".env",
    ])

    for p in candidates:
        if p.exists() and p.is_file():
            try:
                with open(p, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        if "=" in line:
                            key, val = line.split("=", 1)
                            key = key.strip()
                            val = val.strip().strip("\"'")
                            if key and key not in os.environ:
                                os.environ[key] = val
                break
            except Exception:
                pass


def decode_mime_header(header_value: str) -> str:
    """Decode MIME encoded words in email headers safely."""
    if not header_value:
        return ""
    try:
        decoded_parts = decode_header(header_value)
        result = []
        for part, encoding in decoded_parts:
            if isinstance(part, bytes):
                encoding = encoding or "utf-8"
                try:
                    result.append(part.decode(encoding, errors="replace"))
                except Exception:
                    result.append(part.decode("utf-8", errors="replace"))
            else:
                result.append(str(part))
        return " ".join(result)
    except Exception:
        return str(header_value)


def is_promotional_or_bulk(msg: email.message.Message, sender: str, subject: str) -> bool:
    """Determine if an email is bulk, newsletter, or promotional mail."""
    # 1. Standard Bulk & Mailing List Headers
    if msg.get("List-Unsubscribe") or msg.get("List-Unsubscribe-Post"):
        return True
    if msg.get("List-Id") or msg.get("List-Help") or msg.get("List-Archive"):
        return True

    precedence = (msg.get("Precedence") or "").strip().lower()
    if precedence in ("bulk", "list", "junk"):
        return True

    auto_sub = (msg.get("Auto-Submitted") or "").strip().lower()
    if auto_sub and auto_sub != "no":
        return True

    if msg.get("X-Auto-Response-Suppress"):
        return True

    # 2. Known automated/marketing sender patterns
    sender_lower = sender.lower()
    bulk_sender_patterns = [
        r"no-?reply@",
        r"do-?not-?reply@",
        r"newsletter@",
        r"marketing@",
        r"promotions?@",
        r"offers?@",
        r"digest@",
        r"campaign@",
        r"mailer-daemon@",
        r"bounce@",
        r"news@",
        r"updates?@.*(linkedin|facebook|twitter|instagram|tiktok|quora|medium)\.com",
        r"info@mailer\.",
        r"mail@notifications\.",
    ]
    for pattern in bulk_sender_patterns:
        if re.search(pattern, sender_lower):
            return True

    # 3. Common bulk marketing subject patterns
    subject_lower = subject.lower()
    bulk_subject_patterns = [
        r"\b\d+%\s+off\b",
        r"\bdiscount\b",
        r"\bcoupon\b",
        r"\bweekly digest\b",
        r"\bwebinar\b",
        r"\bexclusive deal\b",
        r"\bblack friday\b",
        r"\bcyber monday\b",
        r"\bflash sale\b",
        r"\bunmissable\b",
    ]
    for pattern in bulk_subject_patterns:
        if re.search(pattern, subject_lower):
            return True

    return False


def clean_html_snippet(raw_content: str, max_length: int = 200) -> str:
    """Strip HTML tags and condense whitespace into a clean snippet."""
    if not raw_content:
        return ""
    # Strip HTML tags
    text = re.sub(r"<[^>]+>", " ", raw_content)
    # Unescape HTML entities
    text = html.unescape(text)
    # Collapse multiple whitespaces/newlines
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_length:
        return text[:max_length] + "…"
    return text


def extract_body_snippet(msg: email.message.Message, max_length: int = 200) -> str:
    """Extract snippet preferring text/plain, falling back to stripped text/html."""
    plain_text = None
    html_text = None

    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            cdispo = str(part.get("Content-Disposition") or "")
            if "attachment" in cdispo:
                continue

            try:
                payload = part.get_payload(decode=True)
                if not payload:
                    continue
                charset = part.get_content_charset() or "utf-8"
                content = payload.decode(charset, errors="replace")
                if ctype == "text/plain" and plain_text is None:
                    plain_text = content
                elif ctype == "text/html" and html_text is None:
                    html_text = content
            except Exception:
                continue
    else:
        try:
            payload = msg.get_payload(decode=True)
            if payload:
                charset = msg.get_content_charset() or "utf-8"
                content = payload.decode(charset, errors="replace")
                if msg.get_content_type() == "text/plain":
                    plain_text = content
                else:
                    html_text = content
        except Exception:
            pass

    if plain_text:
        return clean_html_snippet(plain_text, max_length=max_length)
    if html_text:
        return clean_html_snippet(html_text, max_length=max_length)
    return ""


def parse_rfc822_message(raw_bytes: bytes, msg_id: str = "") -> dict:
    """Parse raw RFC-822 bytes into a structured dictionary if not bulk."""
    msg = email.message_from_bytes(raw_bytes)
    sender = decode_mime_header(msg.get("From", "Unknown Sender"))
    subject = decode_mime_header(msg.get("Subject", "(No Subject)"))
    date_str = decode_mime_header(msg.get("Date", ""))

    if is_promotional_or_bulk(msg, sender, subject):
        return None

    snippet = extract_body_snippet(msg, max_length=200)

    # Clean formatted date
    parsed_date = date_str
    try:
        parsed_dt = email.utils.parsedate_to_datetime(date_str)
        if parsed_dt:
            parsed_date = parsed_dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        pass

    return {
        "id": msg_id,
        "sender": sender,
        "subject": subject,
        "date": parsed_date,
        "snippet": snippet,
    }


def fetch_emails_from_server(
    host: str,
    port: int,
    user: str,
    password: str,
    hours: int = 24,
    limit: int = 25,
) -> dict:
    """Connect to IMAP in strict read-only mode and scan for actionable emails."""
    try:
        client = imaplib.IMAP4_SSL(host, port)
        client.login(user, password)
    except Exception as e:
        return {
            "status": "error",
            "message": f"IMAP connection or authentication failed: {str(e)}",
            "emails": [],
        }

    try:
        # STRICT READ-ONLY MODE: Never modifies flags, read status, or labels
        res, _ = client.select("INBOX", readonly=True)
        if res != "OK":
            return {
                "status": "error",
                "message": "Failed to select INBOX in read-only mode.",
                "emails": [],
            }

        # Calculate SINCE date for IMAP search
        cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=hours)
        since_str = cutoff.strftime("%d-%b-%Y")

        search_criteria = f'(SINCE "{since_str}")'
        res, data = client.search(None, search_criteria)
        if res != "OK" or not data or not data[0]:
            return {
                "status": "ok",
                "hours": hours,
                "total_scanned": 0,
                "actionable_count": 0,
                "emails": [],
            }

        msg_ids = data[0].split()
        total_scanned = len(msg_ids)
        # Scan from newest to oldest up to limit * 3 (to allow for bulk filtering)
        recent_ids = msg_ids[-max(limit * 3, 50):]
        recent_ids.reverse()

        actionable_emails = []
        filtered_bulk_count = 0

        for mid in recent_ids:
            if len(actionable_emails) >= limit:
                break
            msg_id_str = mid.decode() if isinstance(mid, bytes) else str(mid)
            # Fetch message body strictly without altering flags
            res, fetch_data = client.fetch(mid, "(BODY.PEEK[])")
            if res != "OK" or not fetch_data:
                continue

            for part in fetch_data:
                if isinstance(part, tuple) and len(part) >= 2:
                    parsed = parse_rfc822_message(part[1], msg_id=msg_id_str)
                    if parsed:
                        actionable_emails.append(parsed)
                    else:
                        filtered_bulk_count += 1
                    break

        return {
            "status": "ok",
            "hours": hours,
            "total_scanned": total_scanned,
            "actionable_count": len(actionable_emails),
            "filtered_bulk_count": filtered_bulk_count,
            "emails": actionable_emails,
        }

    finally:
        try:
            client.close()
        except Exception:
            pass
        try:
            client.logout()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="Read-Only Email Action Scanner")
    parser.add_argument("--hours", type=int, default=24, help="Scan emails received in the last N hours (default: 24)")
    parser.add_argument("--limit", type=int, default=25, help="Maximum actionable emails to return (default: 25)")
    parser.add_argument("--env-file", help="Path to .env file")
    args = parser.parse_args()

    load_env_file(Path(args.env_file) if args.env_file else None)

    imap_host = os.environ.get("IMAP_HOST", "imap.gmail.com")
    imap_port = int(os.environ.get("IMAP_PORT", "993"))
    imap_user = os.environ.get("IMAP_USER")
    imap_pass = os.environ.get("IMAP_APP_PASSWORD")

    if not imap_user or not imap_pass:
        output = {
            "status": "needs_configuration",
            "message": "IMAP credentials not configured. Set IMAP_USER and IMAP_APP_PASSWORD in .env or environment.",
            "emails": [],
        }
        print(json.dumps(output, ensure_ascii=False))
        sys.exit(0)

    result = fetch_emails_from_server(
        host=imap_host,
        port=imap_port,
        user=imap_user,
        password=imap_pass,
        hours=args.hours,
        limit=args.limit,
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
