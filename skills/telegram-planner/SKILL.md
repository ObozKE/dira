---
name: telegram-planner
description: Personal Daily, Weekly, and Monthly Planner with Telegram two-way control, recurring/dated goals, and strict read-only inbox scanning.
---

# Telegram Planner Skill

This skill equips the OpenClaw agent to act as your autonomous personal executive assistant over Telegram. It manages persistent goals across four scopes (weekday routines, exact dates, weekly targets, monthly milestones), monitors your email inbox for high-signal action items in strict read-only mode, and delivers beautifully formatted morning, weekly, and monthly briefings.

## Tools & Scripts Available

All scripts reside in `planner/` within the OpenClaw workspace:
- `python3 planner/manage_goals.py`: Goal & task management CLI.
- `python3 planner/fetch_emails.py`: Strict read-only multi-account IMAP action scanner.
- `python3 planner/setup_automations.py`: Channel and scheduler management.

---

## 1. Natural Language Telegram Message Parsing

When the user messages the Telegram bot, identify the intent and map it to `manage_goals.py`:

### A. Adding Goals & Tasks

| User Message Example | Identified Scope & Target | Command to Execute |
| :--- | :--- | :--- |
| *"Every Wednesday follow up on invoices"* | `scope: weekday`, `target: wednesday` | `python3 planner/manage_goals.py add --scope weekday --target wednesday --title "Follow up on invoices"` |
| *"Every Monday review sprint backlog"* | `scope: weekday`, `target: monday` | `python3 planner/manage_goals.py add --scope weekday --target monday --title "Review sprint backlog"` |
| *"This Friday finish the client pitch"* | `scope: date`, `target: <YYYY-MM-DD of coming Friday>` | `python3 planner/manage_goals.py add --scope date --target YYYY-MM-DD --title "Finish client pitch"` |
| *"On Nov 28 submit VAT returns"* | `scope: date`, `target: 2026-11-28` | `python3 planner/manage_goals.py add --scope date --target 2026-11-28 --title "Submit VAT returns"` |
| *"This week complete module 3 labs"* | `scope: weekly`, `target: current` | `python3 planner/manage_goals.py add --scope weekly --target current --title "Complete module 3 labs"` |
| *"This month complete CCNA lab review"* | `scope: monthly`, `target: current` | `python3 planner/manage_goals.py add --scope monthly --target current --title "Complete CCNA lab review"` |

*Date Resolution Note*: The agent must resolve relative expressions like "this Friday", "next Tuesday", or "tomorrow" to an ISO `YYYY-MM-DD` date based on the current date before executing `manage_goals.py add`.

### B. Completing Tasks
- *"Done with task 3"*, *"Mark 3 done"*, *"Finished invoice follow up"*
  - Look up task ID if mentioned by name, or pass directly:
  - `python3 planner/manage_goals.py complete --id 3`
  - Reply with a brief confirmation: `✅ Marked #3 "Follow up on invoices" as completed!`

### C. Rescheduling Tasks
- *"Move task 2 to next Monday"*, *"Reschedule 4 to 2026-12-01"*
  - `python3 planner/manage_goals.py reschedule --id 2 --target YYYY-MM-DD`
  - Reply with confirmation: `📅 Rescheduled #2 to Monday, YYYY-MM-DD.`

### D. On-Demand Status & Queries
- *"What's left today?"*, *"Show my tasks"*, *"What's on for this week?"*
  - Run `python3 planner/manage_goals.py briefing-data --scope daily` (or `weekly`).
  - Present a concise Telegram summary with pending items.

---

## 2. Generating Briefings

When triggered by scheduled OpenClaw automations or user request (`/daily`, `/weekly`, `/monthly`), follow this three-step pipeline:

### Step 1: Collect Data
1. Fetch goal data:
   - Daily: `python3 planner/manage_goals.py briefing-data --scope daily`
   - Weekly: `python3 planner/manage_goals.py briefing-data --scope weekly`
   - Monthly: `python3 planner/manage_goals.py briefing-data --scope monthly`
2. Fetch email action items:
   - Daily: `python3 planner/fetch_emails.py --hours 24`
   - Weekly: `python3 planner/fetch_emails.py --hours 168`
   - Monthly: `python3 planner/fetch_emails.py --hours 720`

### Step 2: Filter & Synthesize
- Review the emails returned by `fetch_emails.py`:
  - `fetch_emails.py` automatically scans all configured accounts (e.g., Personal, Work, Clients) and tags each email with its originating `account`.
  - Identify actionable requests: pending client queries, invoices, deadlines, calendar confirmations, or approvals.
  - Discard any lingering newsletter or generic notifications.
  - When presenting in Telegram, prefix items with their account badge (e.g. `[Work]`, `[Personal]`) so the user immediately knows which inbox requires attention.
  - If no actionable emails exist or credentials are not yet configured, note that clearly without breaking the briefing.

### Step 3: Format the Telegram Briefing

Deliver scannable messages structured as follows:

#### Daily Briefing Format
```markdown
🌅 *Daily Briefing — [Weekday, Date]*

🎯 *Must Achieve Today*
• [ID] [Task Title] `(Recurring [Weekday])`
• [ID] [Task Title] `(Target: Today)`

📬 *From Your Inbox*
• [Work] *[Sender Name]*: [Key Subject / Action Needed] (e.g., invoice review, response due)
• [Personal] *[Sender Name]*: [Action Needed]
• *(or: "All inboxes clear of urgent action items 👍")*

⚠️ *Carried Over / Overdue*
• [ID] [Task Title] `(Overdue from [Date])`
• *(omit section if none)*

💡 *This Week's Focus*
• [ID] [Weekly Target]

---
_Reply with `done <id>` to complete or `move <id> to <day>` to reschedule._
```

#### Weekly Plan Format
```markdown
🗓 *Weekly Plan — [Week Range: Mon - Sun]*

🎯 *Key Objectives This Week*
• [ID] [Weekly Target Title]

📅 *Routines & Scheduled Milestones*
• *[Weekday]*: [ID] [Routine / Dated Goal]

📬 *High-Priority Inbox Items (Past 7 Days)*
• *[Sender]*: [Action Summary]

⚠️ *Carried Over From Prior Weeks*
• [ID] [Task Title]

🌟 *Monthly Milestone Watch*
• [ID] [Monthly Goal Title]
```

#### Monthly Roadmap Format
```markdown
🚀 *Monthly Strategic Roadmap — [Month Year]*

🏆 *Primary Milestones*
• [ID] [Milestone Title]

⚠️ *Carried Over Objectives*
• [ID] [Task Title]

📬 *Inbox Highlights (Major Threads)*
• *[Sender]*: [Summary]

---
_Stay focused on the big picture. Let me know when targets evolve!_
```
