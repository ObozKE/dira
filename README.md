# Dira — Autonomous Personal Executive Planner AI Agent

A fully local personal executive planner agent running on **OpenClaw** with **Telegram** as your two-way interactive controller and a **strict read-only multi-account email IMAP scanner**.

## Highlights
- **Multi-Account Inbox Monitoring**: Scan across Personal, Work, and client email accounts with zero-risk read-only IMAP. Emails are tagged with their originating account (e.g., `[Work]`, `[Personal]`).
- **Interactive Two-Way Telegram Controller**: Manage persistent goals across 4 distinct scopes (`weekday` routines, `date` deadlines, `weekly` targets, `monthly` roadmaps) and rollover unfinished tasks.
- **3x Daily Briefings + Weekly & Monthly Roadmaps**: Automated high-signal executive briefings scheduled at 08:00, 13:00, and 20:00 daily, Sunday 19:00, and 1st of every month at 08:00 (in `Africa/Nairobi` timezone).
- **100% Private & Local**: Zero paid third-party dependencies, runs on local OpenClaw gateway and local Ollama or free models.

For detailed setup instructions and CLI usage, see [planner/README.md](planner/README.md).
