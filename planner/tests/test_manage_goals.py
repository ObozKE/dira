#!/usr/bin/env python3
"""
test_manage_goals.py - Unit tests for manage_goals.py
"""

import datetime
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Add parent directory to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))
from manage_goals import GoalManager, normalize_date, normalize_weekday, normalize_weekly, normalize_monthly


class TestGoalManager(unittest.TestCase):
    def setUp(self):
        self.temp_file = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self.temp_file.close()
        self.manager = GoalManager(db_path=self.temp_file.name)
        self.ref_date = datetime.date(2026, 11, 22)  # Sunday

    def tearDown(self):
        if os.path.exists(self.temp_file.name):
            os.remove(self.temp_file.name)

    def test_normalizers(self):
        self.assertEqual(normalize_weekday("wed"), "wednesday")
        self.assertEqual(normalize_weekday("FRIDAY"), "friday")
        with self.assertRaises(ValueError):
            normalize_weekday("funday")

        self.assertEqual(normalize_date("2026-11-25"), "2026-11-25")
        self.assertEqual(normalize_date("today", ref_date=self.ref_date), "2026-11-22")
        self.assertEqual(normalize_date("tomorrow", ref_date=self.ref_date), "2026-11-23")

        self.assertEqual(normalize_weekly("current", ref_date=self.ref_date), "2026-W47")
        self.assertEqual(normalize_weekly("2026-W48"), "2026-W48")

        self.assertEqual(normalize_monthly("current", ref_date=self.ref_date), "2026-11")
        self.assertEqual(normalize_monthly("2026-12"), "2026-12")

    def test_add_and_list_tasks(self):
        t1 = self.manager.add_task(
            scope="weekday",
            target="wednesday",
            title="Follow up on invoices",
            ref_date=self.ref_date,
        )
        self.assertEqual(t1["id"], 1)
        self.assertEqual(t1["scope"], "weekday")
        self.assertEqual(t1["target"], "wednesday")
        self.assertEqual(t1["status"], "pending")

        t2 = self.manager.add_task(
            scope="date",
            target="2026-11-27",
            title="Finish client pitch",
            ref_date=self.ref_date,
        )
        self.assertEqual(t2["id"], 2)
        self.assertEqual(t2["scope"], "date")
        self.assertEqual(t2["target"], "2026-11-27")

        t3 = self.manager.add_task(
            scope="weekly",
            target="current",
            title="Review weekly progress",
            ref_date=self.ref_date,
        )
        self.assertEqual(t3["target"], "2026-W47")

        t4 = self.manager.add_task(
            scope="monthly",
            target="current",
            title="Complete CCNA lab review",
            ref_date=self.ref_date,
        )
        self.assertEqual(t4["target"], "2026-11")

        all_tasks = self.manager.list_tasks()
        self.assertEqual(len(all_tasks), 4)

        weekday_tasks = self.manager.list_tasks(scope="weekday")
        self.assertEqual(len(weekday_tasks), 1)
        self.assertEqual(weekday_tasks[0]["title"], "Follow up on invoices")

    def test_complete_date_task(self):
        t = self.manager.add_task(
            scope="date",
            target="2026-11-22",
            title="Deploy updates",
            ref_date=self.ref_date,
        )
        completed = self.manager.complete_task(t["id"])
        self.assertEqual(completed["status"], "completed")
        self.assertIsNotNone(completed["completed_at"])

        pending = self.manager.list_tasks(status="pending")
        self.assertEqual(len(pending), 0)

    def test_complete_weekday_recurring_task(self):
        t = self.manager.add_task(
            scope="weekday",
            target="sunday",
            title="Weekly backup review",
            ref_date=self.ref_date,
        )
        # Complete for today's Sunday
        completed = self.manager.complete_task(t["id"], completion_date="2026-11-22")
        self.assertIn("2026-11-22", completed["completion_history"])
        # Recurring task remains in active system (not destroyed)
        tasks = self.manager.list_tasks(scope="weekday")
        self.assertEqual(len(tasks), 1)

    def test_reschedule_task(self):
        t = self.manager.add_task(
            scope="date",
            target="2026-11-23",
            title="Quarterly prep",
            ref_date=self.ref_date,
        )
        rescheduled = self.manager.reschedule_task(
            task_id=t["id"],
            new_target="2026-11-28",
            ref_date=self.ref_date,
        )
        self.assertEqual(rescheduled["target"], "2026-11-28")
        self.assertEqual(len(rescheduled["rescheduled_history"]), 1)
        self.assertEqual(rescheduled["rescheduled_history"][0]["from_target"], "2026-11-23")

    def test_rollover_logic(self):
        # Task due yesterday
        past_date = (self.ref_date - datetime.timedelta(days=2)).isoformat()
        t = self.manager.add_task(
            scope="date",
            target=past_date,
            title="Unfinished overdue goal",
            ref_date=self.ref_date,
        )
        rolled = self.manager.rollover_tasks(ref_date=self.ref_date)
        self.assertEqual(len(rolled), 1)
        self.assertEqual(rolled[0]["id"], t["id"])
        self.assertEqual(rolled[0]["status"], "carried_over")
        self.assertTrue(rolled[0]["carried_over"])

    def test_briefing_data_daily(self):
        # 1. Recurring for Sunday (today)
        self.manager.add_task("weekday", "sunday", "Sunday routine", ref_date=self.ref_date)
        # 2. Date goal for today
        self.manager.add_task("date", "2026-11-22", "Today priority", ref_date=self.ref_date)
        # 3. Overdue task from 2 days ago
        self.manager.add_task("date", "2026-11-20", "Overdue client email", ref_date=self.ref_date)
        # 4. Weekly goal
        self.manager.add_task("weekly", "current", "Finish lab", ref_date=self.ref_date)

        data = self.manager.get_briefing_data(scope="daily", ref_date=self.ref_date)
        self.assertEqual(data["briefing_type"], "daily")
        self.assertEqual(data["weekday"], "Sunday")
        self.assertEqual(len(data["must_achieve_today"]["recurring_weekday"]), 1)
        self.assertEqual(len(data["must_achieve_today"]["date_goals"]), 1)
        self.assertEqual(len(data["carried_over"]), 1)
        self.assertEqual(data["carried_over"][0]["title"], "Overdue client email")
        self.assertEqual(len(data["current_week_context"]["targets"]), 1)

    def test_briefing_data_weekly_and_monthly(self):
        self.manager.add_task("weekly", "current", "Hit $5k revenue", ref_date=self.ref_date)
        self.manager.add_task("monthly", "current", "Ship v2 release", ref_date=self.ref_date)

        weekly_data = self.manager.get_briefing_data(scope="weekly", ref_date=self.ref_date)
        self.assertEqual(weekly_data["briefing_type"], "weekly")
        self.assertEqual(len(weekly_data["weekly_targets"]), 1)

        monthly_data = self.manager.get_briefing_data(scope="monthly", ref_date=self.ref_date)
        self.assertEqual(monthly_data["briefing_type"], "monthly")
        self.assertEqual(len(monthly_data["milestones"]), 1)


if __name__ == "__main__":
    unittest.main()
