"""Fixes from the school test report: AI Didi must not open by herself, and Day 1 is counted right."""
from __future__ import annotations

import logging
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pragya import guard, main  # noqa: E402
from pragya.store import Store, open_store  # noqa: E402


class QuietRestartTests(unittest.TestCase):
    def test_restart_after_crash_comes_back_quiet(self):
        codes, cmds = iter([1, 0]), []
        guard.supervise(["--x"], logging.getLogger("t"), sleep=lambda s: None,
                        run=lambda cmd, env: cmds.append(cmd) or next(codes))
        self.assertNotIn(guard.QUIET_RESTART, cmds[0])  # the child's own start: normal
        self.assertIn(guard.QUIET_RESTART, cmds[1])  # after the crash: small and silent
        self.assertIn("--x", cmds[1])


class LoginStartTests(unittest.TestCase):
    def test_login_start_without_teacher_setting_exits_before_updating(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(main.paths, "data_dir", return_value=Path(d)), \
                mock.patch.object(main.guard, "setup_logging", return_value=logging.getLogger("t")), \
                mock.patch.object(main.guard, "install_crash_logging"), \
                mock.patch.object(main.guard, "is_child", return_value=False), \
                mock.patch.object(main.guard, "SingleInstance") as lock, \
                mock.patch("pragya.agent.winos.set_autostart") as autostart, \
                mock.patch.object(sys, "argv", ["Pragati.exe", "--startup"]):
            main.main()
        lock.assert_not_called()  # stopped before the update check, so no installer can reopen the app
        autostart.assert_called_once_with(False, "")

    def test_teacher_setting_allows_login_start(self):
        with tempfile.TemporaryDirectory() as d:
            st = open_store(d)
            st.set_setting("autostart_explicit", "1")
            st.close()
            self.assertTrue(main._autostart_allowed(Path(d)))
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(main._autostart_allowed(Path(d)))


class Day1CountTests(unittest.TestCase):
    def test_day1_tour_is_not_a_lesson_today(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(str(Path(d) / "t.db"))
            try:
                sid = store.create_student("Asha", 5, "hi", "🦋", "never")["id"]
                store.record_attempt(sid, "day1:tour", True, 3, {"source": "day1"})
                store.record_attempt(sid, "mission:open_notepad", True, 3, {"source": "live_task"})
                day = store.attempts(sid)[0]["created_at"][:10]
                s = store.learner_summary(sid, day)
                self.assertEqual(s["lessons_today"], 0)
                self.assertTrue(s["tour_done"])
                self.assertEqual(s["missions_today"], 1)
                store.record_attempt(sid, "l0_parts", True, 3, {})
                self.assertEqual(store.learner_summary(sid, day)["lessons_today"], 1)
            finally:
                store.close()

    def test_course_day_counts_days_studied(self):
        """Home shows "Day N": one more for every day with a lesson, task or typing. Old days count once."""
        with tempfile.TemporaryDirectory() as d:
            store = Store(str(Path(d) / "t.db"))
            try:
                sid = store.create_student("Ravi", 6, "hi", "🦁", "never")["id"]
                s = store.learner_summary(sid, "2026-12-18")
                self.assertEqual((s["study_days"], s["studied_today"]), (0, False))
                store.add_skill(sid, "typing", "minutes", 10)
                today = store._all("SELECT substr(created_at,1,10) AS d FROM skill_scores WHERE student_id=?", (sid,))[0]["d"]
                s = store.learner_summary(sid, today)
                self.assertEqual((s["study_days"], s["studied_today"]), (1, True))
                store.record_attempt(sid, "l0_parts", True, 3, {})
                store._exec("UPDATE attempts SET created_at='2026-01-02T10:00:00' WHERE student_id=?", (sid,))
                s = store.learner_summary(sid, today)
                self.assertEqual(s["study_days"], 2)
                self.assertTrue(s["studied_today"])
                self.assertFalse(store.learner_summary(sid, "2030-05-05")["studied_today"])
            finally:
                store.close()

    def test_todays_plan_knows_lessons_first_done_today(self):
        """The day's plan (2 journey lessons + 1 class topic) is made without today's new lessons, so it stays the same
        all day; a lesson done before and only practised again today is not new."""
        with tempfile.TemporaryDirectory() as d:
            store = Store(str(Path(d) / "t.db"))
            try:
                sid = store.create_student("Ravi", 6, "hi", "🦁", "never")["id"]
                store.record_attempt(sid, "l0_parts", True, 3, {})
                store._exec("UPDATE attempts SET created_at='2026-01-02T10:00:00' WHERE student_id=?", (sid,))
                store.record_attempt(sid, "l0_parts", True, 3, {})  # practised again today
                store.record_attempt(sid, "l0_care", True, 2, {})   # new today
                today = store._all("SELECT MAX(substr(created_at,1,10)) AS d FROM attempts")[0]["d"]
                self.assertEqual(store.learner_summary(sid, today)["new_today"], ["l0_care"])
            finally:
                store.close()

    def test_student_cards_show_stars_lessons_and_days(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(str(Path(d) / "t.db"))
            try:
                a = store.create_student("Asha", 5, "hi", "🦋", "never")["id"]
                b = store.create_student("Bina", 7, "hi", "🐯", "never")["id"]
                store.record_attempt(a, "l0_parts", True, 3, {})
                store.record_attempt(a, "l0_care", True, 2, {})
                store.record_attempt(a, "l0_onoff", False, 0, {})
                cards = store.student_cards()
                self.assertEqual((cards[a]["stars"], cards[a]["done"], cards[a]["days"]), (5, 2, 1))
                self.assertNotIn(b, cards)  # new: the page shows "New"
            finally:
                store.close()


class BackFromLiveTaskTests(unittest.TestCase):
    def _agent(self, tmp, opened):
        from pragya.agent import brain
        from pragya.agent.winos import DevOS
        from pragya.safety import Safety

        content = ROOT / "ui" / "content"
        store = Store(str(Path(tmp) / "t.db"))
        sid = store.create_student("Kabir", 6, "hi", "🦁", "never")["id"]
        sdir = Path(tmp) / "student"
        sdir.mkdir()
        a = brain.Agent(content, DevOS(log=lambda *_: None), type("P", (), {"show": lambda *a: None, "hide": lambda *a: None})(),
                        lambda *_: None, lambda *_: None, safety=Safety(content), store=store,
                        student=lambda: {"id": sid, "name": "Kabir", "lang": "hi", "dir": str(sdir)},
                        open_lessons=lambda: opened.append(1), log=lambda *_: None)
        a._mission_file = lambda: Path(tmp) / "missions.json"
        return a, store

    def test_back_to_lessons_after_a_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            opened = []
            a, store = self._agent(tmp, opened)
            try:
                a._task_passed(a.missions[0])
                self.assertEqual(a.pending[0], "mission")  # "Next task" or "Back to lessons"
                self.assertEqual(a.handle("no"), "back_to_lessons")
                self.assertEqual(opened, [1])
            finally:
                store.close()

    def test_lessons_window_asks_who_is_learning_unless_back_from_a_live_task(self):
        import time
        from pragya.api import Api

        api = Api.__new__(Api)
        api._current = {"id": "s1", "name": "A"}
        api._resume = {"sid": "s1", "screen": "livetasks", "at": time.monotonic()}
        self.assertEqual(api._take_resume(), {"sid": "s1", "screen": "livetasks"})  # back from the Live Task
        # पाठ और यात्रा later, with A still the last student: the picture picker, not A's page
        self.assertIsNone(api._take_resume())
        api._resume = {"sid": "s1", "screen": "livetasks", "at": time.monotonic() - Api.RESUME_FOR - 5}
        self.assertIsNone(api._take_resume())  # a hand-back from long ago does not count
        api._current = None
        self.assertIsNone(api._take_resume())  # first start

if __name__ == "__main__":
    unittest.main()
