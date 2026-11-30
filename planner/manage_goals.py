#!/usr/bin/env python3
"""
manage_goals.py - Persistent Goal & Task Manager for OpenClaw Telegram Planner.

Supported Scopes:
  - weekday: Recurring goals tied to day of week (e.g. monday, wednesday).
  - date: One-off goals tied to a specific YYYY-MM-DD date.
  - weekly: Targets tied to an ISO week (e.g. 2026-W47).
  - monthly: Milestones tied to a calendar month (e.g. 2026-11).

Outputs compact JSON for minimal token overhead when called by OpenClaw agents.
"""

import argparse
import datetime
import json
import os
import sys  #not used but may be used in the future
from pathlib import Path

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAY_ABBR = {
    "mon": "monday",
    "tue": "tuesday",
    "tues": "tuesday",
    "wed": "wednesday",
    "thu": "thursday",
    "thur": "thursday",
    "thurs": "thursday",
    "fri": "friday",
    "sat": "saturday",
    "sun": "sunday",
}


def normalize_weekday(target: str) -> str:
    cleaned = target.strip().lower()
    if cleaned in WEEKDAYS:
        return cleaned
    if cleaned in WEEKDAY_ABBR:
        return WEEKDAY_ABBR[cleaned]
    raise ValueError(f"Invalid weekday '{target}'. Must be Monday-Sunday or abbreviation (e.g. mon, wed).")


def normalize_date(target: str, ref_date: datetime.date = None) -> str:
    if ref_date is None:
        ref_date = datetime.date.today()
    cleaned = target.strip().lower()
    if cleaned in ("today", "now"):
        return ref_date.isoformat()
    if cleaned == "tomorrow":
        return (ref_date + datetime.timedelta(days=1)).isoformat()
    try:
        dt = datetime.date.fromisoformat(cleaned)
        return dt.isoformat()
    except ValueError:
        raise ValueError(f"Invalid date format '{target}'. Must be YYYY-MM-DD, 'today', or 'tomorrow'.")


def normalize_weekly(target: str, ref_date: datetime.date = None) -> str:
    if ref_date is None:
        ref_date = datetime.date.today()
    cleaned = target.strip().lower()
    if cleaned in ("current", "this_week", "this week", "today", "now"):
        year, week, _ = ref_date.isocalendar()
        return f"{year}-W{week:02d}"
    if cleaned in ("next_week", "next week"):
        next_w = ref_date + datetime.timedelta(days=7)
        year, week, _ = next_w.isocalendar()
        return f"{year}-W{week:02d}"
    if len(cleaned) == 8 and cleaned[4:6].upper() == "-W":
        year = int(cleaned[:4])
        week = int(cleaned[6:])
        if 1 <= week <= 53:
            return f"{year}-W{week:02d}"
    raise ValueError(f"Invalid weekly target '{target}'. Use 'current' or 'YYYY-Www' (e.g. 2026-W47).")


def normalize_monthly(target: str, ref_date: datetime.date = None) -> str:
    if ref_date is None:
        ref_date = datetime.date.today()
    cleaned = target.strip().lower()
    if cleaned in ("current", "this_month", "this month", "today", "now"):
        return f"{ref_date.year:04d}-{ref_date.month:02d}"
    if cleaned in ("next_month", "next month"):
        next_month = ref_date.month + 1 if ref_date.month < 12 else 1
        next_year = ref_date.year if ref_date.month < 12 else ref_date.year + 1
        return f"{next_year:04d}-{next_month:02d}"
    if len(cleaned) == 7 and cleaned[4] == "-":
        year = int(cleaned[:4])
        month = int(cleaned[5:7])
        if 1 <= month <= 12:
            return f"{year:04d}-{month:02d}"
    raise ValueError(f"Invalid monthly target '{target}'. Use 'current' or 'YYYY-MM' (e.g. 2026-11).")


class GoalManager:
    def __init__(self, db_path: str = None):
        if db_path:
            self.db_path = Path(db_path).resolve()
        else:
            env_path = os.environ.get("OPENCLAW_GOALS_DB")
            if env_path:
                self.db_path = Path(env_path).resolve()
            else:
                self.db_path = (Path(__file__).parent / "goals.json").resolve()
        self.data = self._load()

    def _load(self) -> dict:
        if not self.db_path.exists():
            return {"version": 1, "tasks": []}
        try:
            with open(self.db_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"version": 1, "tasks": []}

    def _save(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.db_path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
        tmp_path.replace(self.db_path)

    def _next_id(self) -> int:
        existing_ids = [t.get("id", 0) for t in self.data.get("tasks", [])]
        return max(existing_ids, default=0) + 1

    def add_task(
        self,
        scope: str,
        target: str,
        title: str,
        description: str = "",
        ref_date: datetime.date = None,
    ) -> dict:
        if ref_date is None:
            ref_date = datetime.date.today()
        scope = scope.lower().strip()
        if scope == "weekday":
            norm_target = normalize_weekday(target)
        elif scope == "date":
            norm_target = normalize_date(target, ref_date)
        elif scope == "weekly":
            norm_target = normalize_weekly(target, ref_date)
        elif scope == "monthly":
            norm_target = normalize_monthly(target, ref_date)
        else:
            raise ValueError(f"Invalid scope '{scope}'. Allowed: weekday, date, weekly, monthly.")

        new_task = {
            "id": self._next_id(),
            "scope": scope,
            "target": norm_target,
            "title": title.strip(),
            "description": description.strip() if description else "",
            "status": "pending",
            "created_at": datetime.datetime.now().isoformat(),
            "completed_at": None,
            "completion_history": [],
            "rescheduled_history": [],
            "carried_over": False,
        }
        self.data["tasks"].append(new_task)
        self._save()
        return new_task

    def list_tasks(
        self,
        scope: str = None,
        status: str = "all",
        target: str = None,
    ) -> list:
        results = []
        for t in self.data.get("tasks", []):
            if scope and t.get("scope") != scope.lower():
                continue
            if target and t.get("target") != target.lower():
                continue
            t_status = t.get("status", "pending")
            if status != "all":
                if status == "pending" and t_status not in ("pending", "carried_over"):
                    continue
                elif status == "completed" and t_status != "completed":
                    continue
                elif status == "carried_over" and t_status != "carried_over":
                    continue
            results.append(t)
        return results

    def complete_task(self, task_id: int, completion_date: str = None) -> dict:
        if completion_date is None:
            completion_date = datetime.date.today().isoformat()
        else:
            completion_date = normalize_date(completion_date)

        for t in self.data.get("tasks", []):
            if t.get("id") == task_id:
                if t.get("scope") == "weekday":
                    history = t.setdefault("completion_history", [])
                    if completion_date not in history:
                        history.append(completion_date)
                    t["completed_at"] = completion_date
                else:
                    t["status"] = "completed"
                    t["completed_at"] = datetime.datetime.now().isoformat()
                self._save()
                return t
        raise KeyError(f"Task ID {task_id} not found.")

    def reschedule_task(
        self,
        task_id: int,
        new_target: str,
        new_scope: str = None,
        ref_date: datetime.date = None,
    ) -> dict:
        if ref_date is None:
            ref_date = datetime.date.today()

        for t in self.data.get("tasks", []):
            if t.get("id") == task_id:
                scope = (new_scope or t.get("scope")).lower().strip()
                if scope == "weekday":
                    norm_target = normalize_weekday(new_target)
                elif scope == "date":
                    norm_target = normalize_date(new_target, ref_date)
                elif scope == "weekly":
                    norm_target = normalize_weekly(new_target, ref_date)
                elif scope == "monthly":
                    norm_target = normalize_monthly(new_target, ref_date)
                else:
                    raise ValueError(f"Invalid scope '{scope}'.")

                t.setdefault("rescheduled_history", []).append({
                    "from_scope": t.get("scope"),
                    "from_target": t.get("target"),
                    "to_scope": scope,
                    "to_target": norm_target,
                    "rescheduled_at": datetime.datetime.now().isoformat(),
                })
                t["scope"] = scope
                t["target"] = norm_target
                t["status"] = "pending"
                t["carried_over"] = False
                self._save()
                return t
        raise KeyError(f"Task ID {task_id} not found.")

    def rollover_tasks(self, ref_date: datetime.date = None) -> list:
        if ref_date is None:
            ref_date = datetime.date.today()
        ref_date_str = ref_date.isoformat()
        ref_year, ref_week, _ = ref_date.isocalendar()
        current_week_str = f"{ref_year}-W{ref_week:02d}"

        rolled_over = []
        for t in self.data.get("tasks", []):
            if t.get("status") not in ("pending", "carried_over"):
                continue

            scope = t.get("scope")
            target = t.get("target")

            is_overdue = False
            if scope == "date" and target < ref_date_str:
                is_overdue = True
            elif scope == "weekly" and target < current_week_str:
                is_overdue = True

            if is_overdue:
                t["carried_over"] = True
                t["status"] = "carried_over"
                rolled_over.append(t)

        if rolled_over:
            self._save()
        return rolled_over

    def get_briefing_data(
        self,
        scope: str = "daily",
        ref_date: datetime.date = None,
    ) -> dict:
        if ref_date is None:
            ref_date = datetime.date.today()
        self.rollover_tasks(ref_date)

        ref_date_str = ref_date.isoformat()
        weekday_name = WEEKDAYS[ref_date.weekday()]
        ref_year, ref_week, _ = ref_date.isocalendar()
        current_week_str = f"{ref_year}-W{ref_week:02d}"
        current_month_str = f"{ref_date.year:04d}-{ref_date.month:02d}"

        if scope == "daily":
            recurring_today = []
            for t in self.data.get("tasks", []):
                if t.get("scope") == "weekday" and t.get("target") == weekday_name:
                    completed = ref_date_str in t.get("completion_history", [])
                    recurring_today.append({
                        "id": t["id"],
                        "title": t["title"],
                        "target": t["target"],
                        "completed_today": completed,
                    })

            dated_today = []
            for t in self.data.get("tasks", []):
                if t.get("scope") == "date" and t.get("target") == ref_date_str:
                    dated_today.append({
                        "id": t["id"],
                        "title": t["title"],
                        "status": t.get("status"),
                    })

            carried_over = []
            for t in self.data.get("tasks", []):
                if t.get("carried_over") and t.get("status") in ("pending", "carried_over"):
                    carried_over.append({
                        "id": t["id"],
                        "title": t["title"],
                        "scope": t.get("scope"),
                        "original_target": t.get("target"),
                    })

            active_weekly = [
                {"id": t["id"], "title": t["title"]}
                for t in self.data.get("tasks", [])
                if t.get("scope") == "weekly" and t.get("target") == current_week_str and t.get("status") == "pending"
            ]

            active_monthly = [
                {"id": t["id"], "title": t["title"]}
                for t in self.data.get("tasks", [])
                if t.get("scope") == "monthly" and t.get("target") == current_month_str and t.get("status") == "pending"
            ]

            return {
                "briefing_type": "daily",
                "date": ref_date_str,
                "weekday": weekday_name.capitalize(),
                "must_achieve_today": {
                    "recurring_weekday": recurring_today,
                    "date_goals": dated_today,
                },
                "carried_over": carried_over,
                "current_week_context": {
                    "week": current_week_str,
                    "targets": active_weekly,
                },
                "current_month_context": {
                    "month": current_month_str,
                    "milestones": active_monthly,
                },
                "summary": {
                    "pending_today_count": sum(1 for r in recurring_today if not r["completed_today"]) + sum(1 for d in dated_today if d["status"] != "completed"),
                    "carried_over_count": len(carried_over),
                },
            }

        elif scope == "weekly":
            # Monday to Sunday of the current week
            monday = ref_date - datetime.timedelta(days=ref_date.weekday())
            sunday = monday + datetime.timedelta(days=6)

            week_targets = [
                {"id": t["id"], "title": t["title"], "status": t.get("status")}
                for t in self.data.get("tasks", [])
                if t.get("scope") == "weekly" and t.get("target") == current_week_str
            ]

            carried_over = [
                {"id": t["id"], "title": t["title"], "scope": t.get("scope"), "original_target": t.get("target")}
                for t in self.data.get("tasks", [])
                if t.get("carried_over") and t.get("status") in ("pending", "carried_over")
            ]

            recurring_weekday = [
                {"id": t["id"], "weekday": t["target"].capitalize(), "title": t["title"]}
                for t in self.data.get("tasks", [])
                if t.get("scope") == "weekday"
            ]

            dated_this_week = [
                {"id": t["id"], "date": t["target"], "title": t["title"], "status": t.get("status")}
                for t in self.data.get("tasks", [])
                if t.get("scope") == "date" and monday.isoformat() <= t.get("target") <= sunday.isoformat()
            ]

            active_monthly = [
                {"id": t["id"], "title": t["title"]}
                for t in self.data.get("tasks", [])
                if t.get("scope") == "monthly" and t.get("target") == current_month_str and t.get("status") == "pending"
            ]

            return {
                "briefing_type": "weekly",
                "week": current_week_str,
                "week_range": f"{monday.isoformat()} to {sunday.isoformat()}",
                "weekly_targets": week_targets,
                "carried_over": carried_over,
                "weekday_routines": recurring_weekday,
                "scheduled_dates": dated_this_week,
                "monthly_milestones": active_monthly,
            }

        elif scope == "monthly":
            month_targets = [
                {"id": t["id"], "title": t["title"], "status": t.get("status")}
                for t in self.data.get("tasks", [])
                if t.get("scope") == "monthly" and t.get("target") == current_month_str
            ]

            carried_over = [
                {"id": t["id"], "title": t["title"], "scope": t.get("scope"), "original_target": t.get("target")}
                for t in self.data.get("tasks", [])
                if t.get("carried_over") and t.get("status") in ("pending", "carried_over")
            ]

            return {
                "briefing_type": "monthly",
                "month": current_month_str,
                "milestones": month_targets,
                "carried_over": carried_over,
            }

        else:
            raise ValueError(f"Unknown briefing scope '{scope}'. Use daily, weekly, or monthly.")


def main():
    parser = argparse.ArgumentParser(description="Persistent Goal & Task Manager CLI")
    parser.add_argument("--db", help="Path to custom goals.json file")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # add
    p_add = subparsers.add_parser("add", help="Add a new goal/task")
    p_add.add_argument("--scope", required=True, choices=["weekday", "date", "weekly", "monthly"])
    p_add.add_argument("--target", required=True, help="Target value (weekday name, YYYY-MM-DD, current/YYYY-Www, current/YYYY-MM)")
    p_add.add_argument("--title", required=True, help="Task title or goal statement")
    p_add.add_argument("--description", default="", help="Optional description")
    p_add.add_argument("--date", help="Reference date (YYYY-MM-DD) for relative calculations")

    # list
    p_list = subparsers.add_parser("list", help="List goals/tasks")
    p_list.add_argument("--scope", choices=["weekday", "date", "weekly", "monthly"])
    p_list.add_argument("--status", choices=["all", "pending", "completed", "carried_over"], default="all")
    p_list.add_argument("--target", help="Filter by exact target")

    # complete
    p_complete = subparsers.add_parser("complete", help="Complete a task by ID")
    p_complete.add_argument("--id", type=int, required=True, help="Task ID")
    p_complete.add_argument("--date", help="Completion date (YYYY-MM-DD, defaults to today)")

    # reschedule
    p_reschedule = subparsers.add_parser("reschedule", help="Reschedule a task")
    p_reschedule.add_argument("--id", type=int, required=True, help="Task ID")
    p_reschedule.add_argument("--target", required=True, help="New target date/week/month/weekday")
    p_reschedule.add_argument("--scope", choices=["weekday", "date", "weekly", "monthly"], help="New scope (optional)")
    p_reschedule.add_argument("--date", help="Reference date (YYYY-MM-DD) for relative calculations")

    # rollover
    p_rollover = subparsers.add_parser("rollover", help="Rollover overdue tasks")
    p_rollover.add_argument("--date", help="Reference date (YYYY-MM-DD, defaults to today)")

    # briefing-data
    p_brief = subparsers.add_parser("briefing-data", help="Generate compact JSON for briefing")
    p_brief.add_argument("--scope", choices=["daily", "weekly", "monthly"], default="daily")
    p_brief.add_argument("--date", help="Reference date (YYYY-MM-DD, defaults to today)")

    args = parser.parse_args()
    manager = GoalManager(db_path=args.db)

    try:
        ref_dt = datetime.date.fromisoformat(args.date) if getattr(args, "date", None) else datetime.date.today()
    except Exception:
        ref_dt = datetime.date.today()

    if args.command == "add":
        task = manager.add_task(
            scope=args.scope,
            target=args.target,
            title=args.title,
            description=args.description,
            ref_date=ref_dt,
        )
        print(json.dumps({"status": "ok", "action": "add", "task": task}, ensure_ascii=False))

    elif args.command == "list":
        tasks = manager.list_tasks(scope=args.scope, status=args.status, target=args.target)
        print(json.dumps({"status": "ok", "count": len(tasks), "tasks": tasks}, ensure_ascii=False))

    elif args.command == "complete":
        task = manager.complete_task(task_id=args.id, completion_date=args.date)
        print(json.dumps({"status": "ok", "action": "complete", "task": task}, ensure_ascii=False))

    elif args.command == "reschedule":
        task = manager.reschedule_task(
            task_id=args.id,
            new_target=args.target,
            new_scope=args.scope,
            ref_date=ref_dt,
        )
        print(json.dumps({"status": "ok", "action": "reschedule", "task": task}, ensure_ascii=False))

    elif args.command == "rollover":
        rolled = manager.rollover_tasks(ref_date=ref_dt)
        print(json.dumps({"status": "ok", "action": "rollover", "count": len(rolled), "tasks": rolled}, ensure_ascii=False))

    elif args.command == "briefing-data":
        data = manager.get_briefing_data(scope=args.scope, ref_date=ref_dt)
        print(json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    main()
