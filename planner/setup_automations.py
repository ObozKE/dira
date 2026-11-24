#!/usr/bin/env python3
"""
setup_automations.py - Automated setup for OpenClaw Telegram Planner.

Configures:
  1. Telegram Channel: openclaw channels add --channel telegram --token <TOKEN>
  2. DM Pairing: openclaw pairing list / openclaw pairing approve <CODE>
  3. Scheduled Briefings (Timezone: Africa/Nairobi):
     - planner-daily-briefing: 0 7 * * * (07:00 AM Daily)
     - planner-weekly-plan: 0 19 * * 0 (07:00 PM Sundays)
     - planner-monthly-roadmap: 0 8 1 * * (08:00 AM 1st of every month)
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def load_env():
    candidates = [
        Path(__file__).parent / ".env",
        Path.cwd() / ".env",
        Path.home() / ".openclaw" / "workspace" / "planner" / ".env",
    ]
    for p in candidates:
        if p.exists() and p.is_file():
            try:
                with open(p, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#") or "=" not in line:
                            continue
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip("\"'")
                        if k and k not in os.environ:
                            os.environ[k] = v
                break
            except Exception:
                pass


def find_openclaw_cli():
    return shutil.which("openclaw") or "openclaw"


def run_cmd(cmd_list, dry_run=False):
    cmd_str = " ".join(cmd_list)
    print(f"\n[EXEC] {cmd_str}")
    if dry_run:
        print("  -> (dry-run skipped)")
        return 0, "(dry-run)"
    try:
        proc = subprocess.run(cmd_list, capture_output=True, text=True, check=False)
        if proc.stdout:
            print(proc.stdout.strip())
        if proc.stderr:
            print(f"[STDERR] {proc.stderr.strip()}", file=sys.stderr)
        return proc.returncode, proc.stdout
    except Exception as e:
        print(f"[ERROR] Failed to execute {cmd_str}: {e}", file=sys.stderr)
        return 1, str(e)


def setup_telegram_channel(token: str, dry_run: bool = False):
    cli = find_openclaw_cli()
    if not token:
        print("[ERROR] Telegram bot token is missing. Set TELEGRAM_BOT_TOKEN in .env or pass --token.")
        return False
    print(">>> Configuring Telegram Channel in OpenClaw...")
    code, _ = run_cmd([cli, "channels", "add", "--channel", "telegram", "--token", token], dry_run=dry_run)
    return code == 0


def check_pairing(dry_run: bool = False):
    cli = find_openclaw_cli()
    print(">>> Checking OpenClaw Telegram Pairing...")
    code, _ = run_cmd([cli, "pairing", "list"], dry_run=dry_run)
    return code == 0


def approve_pairing(code: str, dry_run: bool = False):
    cli = find_openclaw_cli()
    print(f">>> Approving Telegram pairing code {code}...")
    ret, _ = run_cmd([cli, "pairing", "approve", code], dry_run=dry_run)
    return ret == 0


def get_existing_planner_jobs():
    cli = find_openclaw_cli()
    try:
        proc = subprocess.run([cli, "cron", "list", "--json"], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout:
            data = json.loads(proc.stdout)
            jobs = data.get("jobs", [])
            return {j.get("name"): j.get("id") for j in jobs if j.get("name", "").startswith("planner-")}
    except Exception:
        pass
    return {}


def setup_cron_jobs(chat_id: str, tz: str = "Africa/Nairobi", dry_run: bool = False):
    cli = find_openclaw_cli()
    if not chat_id:
        print("[ERROR] Telegram Chat ID is missing. Set TELEGRAM_CHAT_ID in .env or pass --chat-id.")
        return False

    existing_jobs = get_existing_planner_jobs()

    jobs = [
        {
            "name": "planner-morning-briefing",
            "cron": "0 8 * * *",
            "message": (
                "Execute the morning planner briefing: run `python3 planner/manage_goals.py briefing-data --scope daily` "
                "and `python3 planner/fetch_emails.py --hours 14`. Synthesize today's must-achieve goals, recurring routines, "
                "and overnight inbox action items into a clean morning Telegram briefing."
            ),
        },
        {
            "name": "planner-midday-briefing",
            "cron": "0 13 * * *",
            "message": (
                "Execute the midday planner check-in: run `python3 planner/manage_goals.py briefing-data --scope daily` "
                "and `python3 planner/fetch_emails.py --hours 6`. Check remaining open goals for today and highlight urgent "
                "morning email items requiring quick response."
            ),
        },
        {
            "name": "planner-evening-briefing",
            "cron": "0 20 * * *",
            "message": (
                "Execute the evening wrap-up briefing: run `python3 planner/manage_goals.py briefing-data --scope daily` "
                "and `python3 planner/fetch_emails.py --hours 8`. Summarize tasks completed today, list items carried over "
                "for tomorrow, and recap late afternoon inbox actions."
            ),
        },
        {
            "name": "planner-weekly-plan",
            "cron": "0 19 * * 0",
            "message": (
                "Execute the weekly planner briefing: run `python3 planner/manage_goals.py briefing-data --scope weekly` "
                "and `python3 planner/fetch_emails.py --hours 168`. Review goals achieved in the past week, summarize "
                "the upcoming week's focus targets, and scan inbox for pending client deliverables."
            ),
        },
        {
            "name": "planner-monthly-roadmap",
            "cron": "0 8 1 * *",
            "message": (
                "Execute the monthly roadmap briefing: run `python3 planner/manage_goals.py briefing-data --scope monthly` "
                "and `python3 planner/fetch_emails.py --hours 720`. Review monthly milestones, roll over unfinished items, "
                "and outline key strategic objectives for this month."
            ),
        },
    ]

    print(f"\n>>> Registering 5 Scheduled Jobs in OpenClaw Cron (Timezone: {tz})...")
    # Clean up any existing planner-* jobs
    for old_name, old_id in existing_jobs.items():
        print(f"  -> Cleaning up existing job '{old_name}' (ID: {old_id})")
        run_cmd([cli, "cron", "rm", old_id], dry_run=dry_run)

    all_ok = True
    for job in jobs:
        cmd = [
            cli, "cron", "add",
            "--name", job["name"],
            "--cron", job["cron"],
            "--tz", tz,
            "--session", "isolated",
            "--message", job["message"],
            "--announce",
            "--channel", "telegram",
            "--to", str(chat_id),
        ]
        ret, _ = run_cmd(cmd, dry_run=dry_run)
        if ret != 0 and not dry_run:
            all_ok = False
    return all_ok


def check_status(dry_run: bool = False):
    cli = find_openclaw_cli()
    print("\n=== OpenClaw Channels Status ===")
    run_cmd([cli, "channels", "status", "--probe"], dry_run=dry_run)
    print("\n=== OpenClaw Scheduled Automations ===")
    run_cmd([cli, "cron", "list"], dry_run=dry_run)


def main():
    load_env()

    parent_parser = argparse.ArgumentParser(add_help=False)
    parent_parser.add_argument("--token", default=os.environ.get("TELEGRAM_BOT_TOKEN"), help="Telegram Bot Token")
    parent_parser.add_argument("--chat-id", default=os.environ.get("TELEGRAM_CHAT_ID"), help="Telegram Chat ID")
    parent_parser.add_argument("--tz", default="Africa/Nairobi", help="Cron timezone (default: Africa/Nairobi)")
    parent_parser.add_argument("--dry-run", action="store_true", help="Print openclaw commands without executing")

    parser = argparse.ArgumentParser(description="OpenClaw Telegram Planner Setup & Automation Manager", parents=[parent_parser])
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("channel", parents=[parent_parser], help="Configure Telegram channel")
    p_pair = subparsers.add_parser("pairing", parents=[parent_parser], help="List or approve pairing codes")
    p_pair.add_argument("--approve", help="Pairing code to approve")
    subparsers.add_parser("cron", parents=[parent_parser], help="Register the 3 planner cron jobs")
    subparsers.add_parser("status", parents=[parent_parser], help="Probe channels and list cron jobs")
    subparsers.add_parser("all", parents=[parent_parser], help="Configure channel, check pairing, and register cron jobs")

    args = parser.parse_args()
    cmd = args.command or "status"

    if cmd == "channel":
        setup_telegram_channel(token=args.token, dry_run=args.dry_run)
    elif cmd == "pairing":
        if args.approve:
            approve_pairing(code=args.approve, dry_run=args.dry_run)
        else:
            check_pairing(dry_run=args.dry_run)
    elif cmd == "cron":
        setup_cron_jobs(chat_id=args.chat_id, tz=args.tz, dry_run=args.dry_run)
    elif cmd == "status":
        check_status(dry_run=args.dry_run)
    elif cmd == "all":
        setup_telegram_channel(token=args.token, dry_run=args.dry_run)
        check_pairing(dry_run=args.dry_run)
        setup_cron_jobs(chat_id=args.chat_id, tz=args.tz, dry_run=args.dry_run)
        check_status(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
