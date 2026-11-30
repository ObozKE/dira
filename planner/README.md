# Personal Daily, Weekly, and Monthly Planner AI Agent

A fully local personal executive planner agent running on your local **OpenClaw** installation with **Telegram** as your two-way interactive controller and a **strict read-only multi-account email IMAP scanner**.

Supports scanning multiple email inboxes simultaneously (e.g. Personal, Work, Clients) with zero risk of modifying your inboxes.

Zero paid third-party services. Completely private and local.

---

## Architecture Overview

```
 Telegram Chat (Two-Way Interface)
         │                    ▲
  Commands & Goals      Briefings (3x Daily/Weekly/Monthly)
         │                    │
         ▼                    │
 ┌─────────────────────────────────────────────────────────────┐
 │ OpenClaw Gateway (Local WSL Distro: OpenClawGateway)        │
 │                                                             │
 │  ┌────────────────────────┐      ┌────────────────────────┐ │
 │  │ telegram-planner Skill │ <──> │ OpenClaw Automations   │ │
 │  │ (skills/telegram-      │      │ (08:00, 13:00, 20:00,  │ │
 │  │  planner/SKILL.md)     │      │  Sun 19:00, 1st 08:00) │ │
 │  └───────────┬────────────┘      └───────────┬────────────┘ │
 │              │                               │              │
 │              ▼                               ▼              │
 │  ┌───────────────────────┐       ┌────────────────────────┐ │
 │  │   manage_goals.py     │       │    fetch_emails.py     │ │
 │  │ (weekday, date,       │       │ (Strict read-only      │ │
 │  │  weekly, monthly)     │       │  multi-account scanner)│ │
 │  └───────────┬───────────┘       └───────────┬────────────┘ │
 │              │                               │              │
 │              ▼                               ▼              │
 │        [goals.json]                  Multiple Inboxes       │
 │                                   (Personal, Work, etc.)    │
 │                                   [Read-Only, Unchanged]    │
 └─────────────────────────────────────────────────────────────┘
```

---

## Quick Setup Runbook

### 1. Telegram Bot Token & Chat ID
1. Open Telegram and search for [@BotFather](https://t.me/BotFather).
2. Send `/newbot`, name your bot (e.g., `MyPersonalPlannerBot`), and copy the provided API token.
3. Message [@userinfobot](https://t.me/userinfobot) or your bot to note your personal Telegram User/Chat ID.

### 2. Email IMAP App Passwords (Read-Only)
For each email account you want monitored:
- **Gmail / Google Workspace**: Go to Google Account > **Security** > **2-Step Verification** > **App passwords**. Generate an App password named `OpenClaw Planner` (`xxxx xxxx xxxx xxxx`).
- **Outlook / Hotmail / Office365**: Security settings > App passwords.
- **Custom / Work IMAP**: Use your IMAP credentials with SSL port `993`.
- *Safety Guarantee*: `fetch_emails.py` uses `mailbox.select("INBOX", readonly=True)`, ensuring your inbox is strictly scanned without altering read flags, modifying labels, or deleting messages.

### 3. Multi-Account `.env` Configuration
Inside `planner/`:
```bash
cp .env.example .env
```
Edit `.env` to configure one or more accounts:
```env
# Primary Account (e.g., Personal)
IMAP_ACCOUNT_NAME=Personal
IMAP_HOST=imap.gmail.com
IMAP_PORT=993
IMAP_USER=personal@gmail.com
IMAP_APP_PASSWORD=xxxx-xxxx-xxxx-xxxx

# Secondary Account (Numbered: _2, _3, _4, ...)
IMAP_ACCOUNT_NAME_2=Work
IMAP_HOST_2=imap.gmail.com
IMAP_PORT_2=993
IMAP_USER_2=work@company.com
IMAP_APP_PASSWORD_2=yyyy-yyyy-yyyy-yyyy

# Additional Account by Named Suffix (e.g., _CLIENT)
# IMAP_ACCOUNT_NAME_CLIENT=Consulting
# IMAP_HOST_CLIENT=imap.gmail.com
# IMAP_PORT_CLIENT=993
# IMAP_USER_CLIENT=consulting@client.com
# IMAP_APP_PASSWORD_CLIENT=zzzz-zzzz-zzzz-zzzz

# Telegram Bot Credentials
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

# 3. Register the 5 isolated cron briefing jobs in Africa/Nairobi timezone
python3 planner/setup_automations.py cron
```

The 5 automated briefing jobs registered:
- **`planner-daily-morning`**: `0 8 * * *` (Daily at 8:00 AM)
- **`planner-daily-midday`**: `0 13 * * *` (Daily at 1:00 PM)
- **`planner-daily-evening`**: `0 20 * * *` (Daily at 8:00 PM)
- **`planner-weekly-plan`**: `0 19 * * 0` (Every Sunday at 7:00 PM)
- **`planner-monthly-roadmap`**: `0 8 1 * *` (1st of every month at 8:00 AM)

---

## Interacting via Telegram

You can message your Telegram bot naturally:

- **Add Weekday Routine**: *"Every Wednesday follow up on invoices"*
- **Add Dated Goal**: *"This Friday finish the client pitch"*
- **Add Weekly Target**: *"This week complete CCNA labs"*
- **Add Monthly Milestone**: *"This month achieve $10k MRR"*
- **Complete Task**: *"Done with task 1"* or *"Finished client pitch"*
- **Reschedule Task**: *"Move task 2 to next Monday"*
- **Check Status**: *"What's left today?"* or *"Show my goals"*

---

## Multi-Account Email Scanner CLI

```bash
# List all configured accounts (safely without revealing passwords)
python3 planner/fetch_emails.py --list-accounts

# Scan all configured accounts (last 24 hours)
python3 planner/fetch_emails.py --hours 24 --limit 20

# Scan a single specific account by name or email
python3 planner/fetch_emails.py --account Work --hours 24

# Scan for weekly review (last 7 days)
python3 planner/fetch_emails.py --hours 168

# Scan for monthly review (last 30 days)
python3 planner/fetch_emails.py --hours 720
```

---

## Goal Management CLI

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

---

## Running the Verification Test Suite

```bash
python3 -m unittest discover -s planner/tests -p "test_*.py" -v
```
