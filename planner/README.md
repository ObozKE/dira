# Personal Daily, Weekly, and Monthly Planner AI Agent

A fully local personal executive planner agent running on your local **OpenClaw** installation with **Telegram** as your two-way interactive controller and a **strict read-only Gmail IMAP scanner**.

Zero paid third-party services. Completely private and local.

---

## Architecture Overview

```
 Telegram Chat (Two-Way Interface)
         │                    ▲
  Commands & Goals      Briefings (Daily/Weekly/Monthly)
         │                    │
         ▼                    │
 ┌─────────────────────────────────────────────────────────────┐
 │ OpenClaw Gateway (Local WSL Distro: OpenClawGateway)        │
 │                                                             │
 │  ┌────────────────────────┐      ┌────────────────────────┐ │
 │  │ telegram-planner Skill │ <──> │ OpenClaw Automations   │ │
 │  │ (skills/telegram-      │      │ (07:00 Daily,          │ │
 │  │  planner/SKILL.md)     │      │  Sun 19:00, 1st 08:00) │ │
 │  └───────────┬────────────┘      └───────────┬────────────┘ │
 │              │                               │              │
 │              ▼                               ▼              │
 │  ┌───────────────────────┐       ┌────────────────────────┐ │
 │  │   manage_goals.py     │       │    fetch_emails.py     │ │
 │  │ (weekday, date,       │       │ (Strict read-only      │ │
 │  │  weekly, monthly)     │       │  IMAP action scanner)  │ │
 │  └───────────┬───────────┘       └───────────┬────────────┘ │
 │              ▼                               │              │
 │        [goals.json]                          ▼              │
 │                                         Gmail Inbox         │
 │                                    (Read-Only, Unchanged)   │
 └─────────────────────────────────────────────────────────────┘
```

---

## Quick Setup Runbook

### 1. Telegram Bot Token & Chat ID
1. Open Telegram and search for [@BotFather](https://t.me/BotFather).
2. Send `/newbot`, name your bot (e.g., `MyPersonalPlannerBot`), and copy the provided API token.
3. Message [@userinfobot](https://t.me/userinfobot) or your bot to note your personal Telegram User/Chat ID.

### 2. Gmail IMAP App Password (Read-Only)
1. In your Google Account, navigate to **Security** > **2-Step Verification** > **App passwords**.
2. Create an App password named `OpenClaw Planner` and copy the 16-character password (`xxxx xxxx xxxx xxxx`).
3. *Note*: `fetch_emails.py` uses `mailbox.select("INBOX", readonly=True)`, ensuring your inbox is strictly scanned without altering read flags, modifying labels, or deleting messages.

### 3. Configure `.env`
Inside `~/.openclaw/workspace/planner/`:
```bash
cp .env.example .env
```
Edit `.env` with your credentials:
```env
IMAP_HOST=imap.gmail.com
IMAP_PORT=993
IMAP_USER=your_email@gmail.com
IMAP_APP_PASSWORD=xxxx-xxxx-xxxx-xxxx

TELEGRAM_BOT_TOKEN=your_bot_token_from_botfather
TELEGRAM_CHAT_ID=your_telegram_chat_id
```

### 4. Connect Telegram & Register Automations
Run the setup script:
```bash
python3 planner/setup_automations.py all
```
Or run individual steps:
```bash
# 1. Connect Telegram Bot
python3 planner/setup_automations.py channel

# 2. Check and approve DM pairing (if prompted)
python3 planner/setup_automations.py pairing

# 3. Register the 3 cron jobs in Africa/Nairobi timezone
python3 planner/setup_automations.py cron
```

The 3 isolated automation jobs registered:
- **`planner-daily-briefing`**: `0 7 * * *` (Daily at 7:00 AM)
- **`planner-weekly-plan`**: `0 19 * * 0` (Every Sunday at 7:00 PM)
- **`planner-monthly-roadmap`**: `0 8 1 * *` (1st of every month at 8:00 AM)

---

## Interacting via Telegram

You can message your Telegram bot naturally:

- **Add Weekday Routine**: *"Every Wednesday follow up on invoices"*
- **Add Dated Goal**: *"This Friday finish the client pitch"*
- **Add Weekly Target**: *"This week complete CCNA labs"*
- **Add Monthly Milestone**: *"This month achieve \$10k MRR"*
- **Complete Task**: *"Done with task 1"* or *"Finished client pitch"*
- **Reschedule Task**: *"Move task 2 to next Monday"*
- **Check Status**: *"What's left today?"* or *"Show my goals"*

---

## Manual CLI Usage & Testing

### Goal Management CLI
```bash
# Add goals
python3 planner/manage_goals.py add --scope weekday --target wednesday --title "Follow up on invoices"
python3 planner/manage_goals.py add --scope date --target 2026-11-27 --title "Client pitch presentation"
python3 planner/manage_goals.py add --scope weekly --target current --title "Review cloud architecture"
python3 planner/manage_goals.py add --scope monthly --target current --title "Complete CCNA lab review"

# List goals
python3 planner/manage_goals.py list --status pending

# Complete a task
python3 planner/manage_goals.py complete --id 1

# Reschedule a task
python3 planner/manage_goals.py reschedule --id 2 --target 2026-11-30

# Generate compact briefing JSON
python3 planner/manage_goals.py briefing-data --scope daily
```

### Email Action Scanner CLI
```bash
# Scan last 24 hours (daily)
python3 planner/fetch_emails.py --hours 24 --limit 20

# Scan last 7 days (weekly)
python3 planner/fetch_emails.py --hours 168

# Scan last 30 days (monthly)
python3 planner/fetch_emails.py --hours 720
```

---

## Running the Verification Test Suite
```bash
python3 -m unittest discover -s planner/tests -p "test_*.py" -v
```
