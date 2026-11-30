#!/usr/bin/env python3
"""
sample_briefing.py - Dry-run demonstration generating exact Telegram-ready briefings.
"""

import datetime
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from manage_goals import GoalManager


def generate_sample_daily_briefing(ref_date_str: str = "2026-11-25"):
    ref_dt = datetime.date.fromisoformat(ref_date_str)
    manager = GoalManager()

    # 1. Fetch briefing data from GoalManager
    goal_data = manager.get_briefing_data(scope="daily", ref_date=ref_dt)

    # 2. Simulated high-signal email data (filtered through fetch_emails heuristics across multiple accounts)
    sample_emails = [
        {
            "account": "Work",
            "sender": "David Miller <david.miller@apexcapital.co>",
            "subject": "Invoice #INV-2026-88 payment release confirmation needed",
            "date": "2026-11-25 08:15",
            "snippet": "Hi, our finance team has the disbursement ready for the invoice. Could you confirm the updated VAT breakdown so we can release the wire today?",
        },
        {
            "account": "Personal",
            "sender": "Elena Vance <elena@vanceconsulting.io>",
            "subject": "Client Pitch Deck Review - Slides 12-15 feedback",
            "date": "2026-11-24 18:40",
            "snippet": "Attached are our notes on the enterprise integration architecture slides. The proposal looks solid, let's lock the final version before Friday.",
        },
    ]

    # 3. Format Telegram Message
    lines = []
    lines.append(f"🌅 *Daily Briefing — {goal_data['weekday']}, {goal_data['date']}*\n")

    # Section 1: Must Achieve Today
    lines.append("🎯 *Must Achieve Today*")
    has_today = False
    for item in goal_data["must_achieve_today"]["recurring_weekday"]:
        status_icon = "✅" if item["completed_today"] else "⬜"
        lines.append(f"  {status_icon} *#{item['id']}* {item['title']} `(Every {item['target'].capitalize()})`")
        has_today = True
    for item in goal_data["must_achieve_today"]["date_goals"]:
        status_icon = "✅" if item["status"] == "completed" else "⬜"
        lines.append(f"  {status_icon} *#{item['id']}* {item['title']} `(Target: Today)`")
        has_today = True
    if not has_today:
        lines.append("  _No specific deadlines set for today._")
    lines.append("")

    # Section 2: Action Items From Inbox
    lines.append("📬 *From Your Inbox (Action Items)*")
    if sample_emails:
        for em in sample_emails:
            acc_badge = f"[{em['account']}] " if em.get("account") else ""
            lines.append(f"  • {acc_badge}*{em['sender'].split('<')[0].strip()}*: _{em['subject']}_")
            lines.append(f"    ↳ {em['snippet']}")
    else:
        lines.append("  • _Inbox clear of urgent action items 👍_")
    lines.append("")

    # Section 3: Carried Over / Overdue
    if goal_data["carried_over"]:
        lines.append("⚠️ *Carried Over / Overdue*")
        for item in goal_data["carried_over"]:
            orig = item.get("original_target", "prior cycle")
            lines.append(f"  • *#{item['id']}* {item['title']} `(Overdue from {orig})`")
        lines.append("")

    # Section 4: High-level Horizon
    lines.append("💡 *Active Horizons*")
    month_context = goal_data.get("current_month_context", {})
    if month_context.get("milestones"):
        for m in month_context["milestones"]:
            lines.append(f"  • 🌟 *Month Goal (#{m['id']})*: {m['title']}")
    lines.append("")

    lines.append("────────────────────────")
    lines.append("_Reply `done <id>` to complete or `move <id> to <date>` to reschedule._")

    telegram_message = "\n".join(lines)
    return telegram_message


if __name__ == "__main__":
    ref = sys.argv[1] if len(sys.argv) > 1 else "2026-11-25"
    print(generate_sample_daily_briefing(ref))
