#!/usr/bin/env python3
"""
fetch_emails.py - Read-Only Multi-Account Email Action Scanner for OpenClaw Telegram Planner.

Features:
  - Supports multiple email accounts simultaneously (Personal, Work, Client, etc.)
  - Strict read-only IMAP connection: mailbox.select("INBOX", readonly=True)
  - Credentials loaded exclusively from environment or .env file (never committed).
  - Automatically filters promotional, marketing, and bulk newsletter emails.
  - Returns compact JSON with actionable items tagged with their originating account.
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


def get_configured_accounts() -> list:
    """
    Discover all configured IMAP accounts from environment variables.
    
    Supported configurations:
      1. Primary account:
         IMAP_USER, IMAP_APP_PASSWORD, IMAP_HOST (default imap.gmail.com), IMAP_PORT (default 993), IMAP_ACCOUNT_NAME
      2. Numbered accounts:
         IMAP_USER_2, IMAP_APP_PASSWORD_2, IMAP_HOST_2, IMAP_PORT_2, IMAP_ACCOUNT_NAME_2
         IMAP_USER_3, ...
      3. Named suffix accounts:
         IMAP_USER_WORK, IMAP_APP_PASSWORD_WORK, IMAP_HOST_WORK, IMAP_PORT_WORK, IMAP_ACCOUNT_NAME_WORK
         IMAP_USER_PERSONAL, etc.
      4. Single JSON array:
         IMAP_ACCOUNTS_JSON='[{"name": "Work", "user": "...", "password": "...", "host": "...", "port": 993}]'
    """
    accounts = []
    seen_users = set()

    # 1. Check for single JSON array in IMAP_ACCOUNTS_JSON
    json_raw = os.environ.get("IMAP_ACCOUNTS_JSON")
    if json_raw:
        try:
            parsed = json.loads(json_raw)
            if isinstance(parsed, list):
                for acc in parsed:
                    u = acc.get("user")
                    p = acc.get("password") or acc.get("app_password")
                    if u and p and u not in seen_users:
                        seen_users.add(u)
                        accounts.append({
                            "name": acc.get("name") or u.split("@")[0].capitalize(),
                            "host": acc.get("host") or "imap.gmail.com",
                            "port": int(acc.get("port") or 993),
                            "user": u,
                            "password": p,
                        })
        except Exception:
            pass

    # 2. Check primary default account (IMAP_USER)
    primary_user = os.environ.get("IMAP_USER")
    primary_pass = os.environ.get("IMAP_APP_PASSWORD") or os.environ.get("IMAP_PASSWORD")
    if primary_user and primary_pass and primary_user not in seen_users:
        seen_users.add(primary_user)
        accounts.append({
            "name": os.environ.get("IMAP_ACCOUNT_NAME") or "Primary",
            "host": os.environ.get("IMAP_HOST", "imap.gmail.com"),
            "port": int(os.environ.get("IMAP_PORT", "993")),
            "user": primary_user,
            "password": primary_pass,
        })

    # 3. Check numbered or named suffix accounts (IMAP_USER_<SUFFIX>)
    seen_suffixes = set()
    for key in sorted(os.environ.keys()):
        m = re.match(r"^IMAP_USER_(.+)$", key, re.IGNORECASE)
        if m:
            suffix = m.group(1).upper()
            if suffix in seen_suffixes:
                continue
            seen_suffixes.add(suffix)

            user_val = os.environ.get(key)
            pass_val = (
                os.environ.get(f"IMAP_APP_PASSWORD_{suffix}")
                or os.environ.get(f"IMAP_PASSWORD_{suffix}")
                or os.environ.get(f"IMAP_APP_PASSWORD_{m.group(1)}")
            )
            if user_val and pass_val and user_val not in seen_users:
                seen_users.add(user_val)
                name_val = (
                    os.environ.get(f"IMAP_ACCOUNT_NAME_{suffix}")
                    or os.environ.get(f"IMAP_ACCOUNT_NAME_{m.group(1)}")
                    or (f"Account {suffix}" if suffix.isdigit() else suffix.capitalize())
                )
                host_val = (
                    os.environ.get(f"IMAP_HOST_{suffix}")
                    or os.environ.get(f"IMAP_HOST_{m.group(1)}")
                    or os.environ.get("IMAP_HOST", "imap.gmail.com")
                )
                port_val = int(
                    os.environ.get(f"IMAP_PORT_{suffix}")
                    or os.environ.get(f"IMAP_PORT_{m.group(1)}")
                    or os.environ.get("IMAP_PORT", "993")
                )
                accounts.append({
                    "name": name_val,
                    "host": host_val,
                    "port": port_val,
                    "user": user_val,
                    "password": pass_val,
                })

    return accounts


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
        r"donotreply@",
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
    text = re.sub(r"<[^>]+>", " ", raw_content)
    text = html.unescape(text)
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
            "message": f"IMAP connection or authentication failed for {user}: {str(e)}",
            "emails": [],
        }

    try:
        # STRICT READ-ONLY MODE: Never modifies flags, read status, or labels
        res, _ = client.select("INBOX", readonly=True)
        if res != "OK":
            return {
                "status": "error",
                "message": f"Failed to select INBOX in read-only mode for {user}.",
                "emails": [],
            }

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
                "filtered_bulk_count": 0,
                "emails": [],
            }

        msg_ids = data[0].split()
        total_scanned = len(msg_ids)
        recent_ids = msg_ids[-max(limit * 3, 50):]
        recent_ids.reverse()

        actionable_emails = []
        filtered_bulk_count = 0

        for mid in recent_ids:
            if len(actionable_emails) >= limit:
                break
            msg_id_str = mid.decode() if isinstance(mid, bytes) else str(mid)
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


def fetch_emails_from_all_accounts(
    accounts: list,
    hours: int = 24,
    limit: int = 25,
) -> dict:
    """
    Scan all configured accounts concurrently/sequentially and aggregate results.
    Each email item is tagged with its account name for clean user presentation.
    """
    if not accounts:
        return {
            "status": "needs_configuration",
            "message": "No IMAP accounts configured. Set IMAP_USER and IMAP_APP_PASSWORD in .env.",
            "accounts_scanned": 0,
            "emails": [],
        }

    all_emails = []
    total_scanned = 0
    filtered_bulk_count = 0
    account_errors = []

    for acc in accounts:
        acc_name = acc["name"]
        res = fetch_emails_from_server(
            host=acc["host"],
            port=acc["port"],
            user=acc["user"],
            password=acc["password"],
            hours=hours,
            limit=limit,
        )

        if res.get("status") == "error":
            account_errors.append({
                "account": acc_name,
                "user": acc["user"],
                "error": res.get("message"),
            })
            continue

        total_scanned += res.get("total_scanned", 0)
        filtered_bulk_count += res.get("filtered_bulk_count", 0)

        for em in res.get("emails", []):
            em_copy = dict(em)
            em_copy["account"] = acc_name
            all_emails.append(em_copy)

    # Sort aggregated emails by date descending
    def sort_key(x):
        return x.get("date") or ""

    all_emails.sort(key=sort_key, reverse=True)

    status = "ok"
    if account_errors and not all_emails:
        status = "partial_error" if len(account_errors) < len(accounts) else "error"

    return {
        "status": status,
        "hours": hours,
        "accounts_scanned": len(accounts),
        "total_scanned": total_scanned,
        "actionable_count": len(all_emails),
        "filtered_bulk_count": filtered_bulk_count,
        "account_errors": account_errors,
        "emails": all_emails[:limit],
    }


def main():
    parser = argparse.ArgumentParser(description="Read-Only Multi-Account Email Action Scanner")
    parser.add_argument("--hours", type=int, default=24, help="Scan emails received in the last N hours (default: 24)")
    parser.add_argument("--limit", type=int, default=25, help="Maximum actionable emails to return (default: 25)")
    parser.add_argument("--env-file", help="Path to .env file")
    parser.add_argument("--account", help="Scan only a specific account by name or email")
    parser.add_argument("--list-accounts", action="store_true", help="List configured accounts safely without passwords")
    args = parser.parse_args()

    load_env_file(Path(args.env_file) if args.env_file else None)

    accounts = get_configured_accounts()

    if args.list_accounts:
        safe_list = [
            {"name": a["name"], "user": a["user"], "host": a["host"], "port": a["port"]}
            for a in accounts
        ]
        print(json.dumps({"count": len(safe_list), "accounts": safe_list}, indent=2))
        sys.exit(0)

    if not accounts:
        output = {
            "status": "needs_configuration",
            "message": "No IMAP accounts configured. Add IMAP_USER and IMAP_APP_PASSWORD (and optionally IMAP_USER_2, IMAP_USER_WORK, etc.) in .env.",
            "accounts_scanned": 0,
            "emails": [],
        }
        print(json.dumps(output, ensure_ascii=False))
        sys.exit(0)

    if args.account:
        filter_acc = args.account.lower()
        accounts = [
            a for a in accounts
            if a["name"].lower() == filter_acc or a["user"].lower() == filter_acc
        ]
        if not accounts:
            print(json.dumps({
                "status": "error",
                "message": f"Account '{args.account}' not found among configured accounts.",
                "emails": [],
            }, ensure_ascii=False))
            sys.exit(1)

    result = fetch_emails_from_all_accounts(
        accounts=accounts,
        hours=args.hours,
        limit=args.limit,
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
