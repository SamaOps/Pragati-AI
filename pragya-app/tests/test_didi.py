"""Pragati didi: badges, typing scores, help, surveys and days (laptop store)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pragya.store import Store


class DidiStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.temp.name) / "t.db"))
        self.sid = self.store.create_student("Asha", 6, "hi", "🦁", "never")["id"]

    def tearDown(self):
        self.store.close() if hasattr(self.store, "close") else None
        self.temp.cleanup()

    def kinds(self):
        return [r["kind"] for r in self.store.pending_sync(500)]

    def test_badge_is_given_once_and_synced_once(self):
        self.assertTrue(self.store.award_badge(self.sid, "first_words"))
        self.assertFalse(self.store.award_badge(self.sid, "first_words"))
        self.assertFalse(self.store.award_badge(self.sid, "made_up"))
        self.assertEqual(self.kinds().count("badge"), 1)
        self.assertEqual([b["badge_id"] for b in self.store.badges(self.sid)], ["first_words"])

    def test_typing_lesson_keeps_speed_and_accuracy(self):
        self.store.record_attempt(self.sid, "l2_type", True, 3, {"mistakes": 0, "wpm": 12, "accuracy": 94})
        self.store.record_attempt(self.sid, "l7_intro", True, 3, {"fluency": 3, "wpm": 80})  # speaking, not typing
        s = self.store.learner_summary(self.sid, self.store_today())
        self.assertEqual([r["value"] for r in s["wpm"]], [12])
        self.assertEqual([r["value"] for r in s["accuracy"]], [94])
        attempt = [r for r in self.store.pending_sync(500) if r["kind"] == "attempt"][0]
        payload = attempt["payload"] if isinstance(attempt["payload"], dict) else json.loads(attempt["payload"])
        self.assertEqual(payload.get("wpm"), 12)

    def test_goal_from_yesterday_shows_today(self):
        self.store.close_day(self.sid, "2026-12-10", 2, "Type your village name")
        s = self.store.learner_summary(self.sid, "2026-12-11")
        self.assertEqual(s["goal_today"], "Type your village name")
        self.assertFalse(s["closed_today"])
        self.store.mark_warmup(self.sid, "2026-12-11", "balloons")
        self.assertTrue(self.store.learner_summary(self.sid, "2026-12-11")["warmup_done"])

    def test_survey_each_wave_once_and_only_valid_answers(self):
        self.assertTrue(self.store.save_survey(self.sid, "start", {"laptop": 1, "typing": 2, "try": 3}))
        self.assertFalse(self.store.save_survey(self.sid, "start", {"laptop": 3}))
        self.assertFalse(self.store.save_survey(self.sid, "week99", {"laptop": 3}))
        self.assertEqual(self.store.learner_summary(self.sid, self.store_today())["surveys"], ["start"])

    def test_help_is_counted_and_synced(self):
        self.store.log_help(self.sid, "l1_click", 2, "mentor", 4, 80)
        self.assertEqual(self.store.learner_summary(self.sid, self.store_today())["help_count"], 1)
        self.assertIn("help", self.kinds())

    def test_streak_counts_days_in_a_row(self):
        for day in ("2026-12-09", "2026-12-10", "2026-12-11"):
            self.store._exec("INSERT INTO attempts (student_id, lesson_id, passed, stars, detail, created_at) VALUES (?,?,?,?,?,?)",
                             (self.sid, "l0_meet", 1, 3, "{}", day + "T05:00:00+00:00"))
        self.assertEqual(self.store.learner_summary(self.sid, "2026-12-11")["streak"], 3)
        self.assertEqual(self.store.learner_summary(self.sid, "2026-12-13")["streak"], 0)

    def store_today(self):
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).date().isoformat()


if __name__ == "__main__":
    unittest.main()


class ExpectedAnswerTests(unittest.TestCase):
    """The answers a screen waits for are tried first (Vosk closed list) and given to Whisper as hints."""

    def _api(self, heard):
        from unittest.mock import MagicMock
        from pragya.api import Api
        api = Api.__new__(Api)
        api._log = lambda *_: None
        api._js = lambda *_: None
        api._stt = MagicMock()
        api._stt.listen.return_value = {"ok": True, "text": heard, "conf": 0.5}
        api._stt.rehear.return_value = {"text": "हां", "conf": 0.9}
        api._understood = lambda t: False
        api._vocab = lambda lang: ["हां"]
        api._command_phrases = lambda lang: ["आगे"]
        return api

    def test_expected_words_go_first_in_the_right_script(self):
        api = self._api("माउस")
        api.listen("hi", expect=["माउस", "Mouse", "कीबोर्ड"])
        kw = api._stt.listen.call_args.kwargs
        self.assertEqual(kw["commands"], ["माउस", "कीबोर्ड", "आगे"])
        self.assertEqual(kw["hints"], ["माउस", "mouse", "कीबोर्ड"])

    def test_an_expected_answer_is_not_heard_again(self):
        api = self._api("माउस")
        self.assertEqual(api.listen("hi", expect=["माउस"])["text"], "माउस")
        api._stt.rehear.assert_not_called()

    def test_without_expect_nothing_changes(self):
        api = self._api("कुछ")
        api.listen("hi")
        self.assertIsNone(api._stt.listen.call_args.kwargs["hints"])


class StageTwoThreeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.temp.name) / "t.db"))
        self.sid = self.store.create_student("Ravi", 8, "hi", "🐯", "little")["id"]

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_prompt_formula(self):
        from pragya.prompting import check_prompt
        self.assertEqual(check_prompt("rain")["next"], "short")
        r = check_prompt("Explain how rain is made")
        self.assertEqual((r["parts"]["who"], r["parts"]["what"], r["parts"]["format"]), (False, True, False))
        self.assertEqual(r["next"], "who")
        self.assertEqual(check_prompt("I am a class 6 student. Explain how rain is made")["next"], "format")
        self.assertEqual(check_prompt("I am a class 6 student. Explain how rain is made in 4 simple points.")["score"], 3)
        self.assertEqual(check_prompt("मैं कक्षा 7 का छात्र हूँ। बारिश कैसे बनती है, 5 पॉइंट में समझाओ")["score"], 3)
        self.assertEqual(check_prompt("Main class 8 mein hoon, mujhe ek chhutti ki chitthi likh ke do, 5 lines mein")["score"], 3)

    def test_my_words_stay_local_and_clean(self):
        w = self.store.set_my_words(self.sid, {"place": "  Sitapur  ", "phone": "9876543210", "likes": "cricket"})
        self.assertEqual(w, {"place": "Sitapur", "likes": "cricket"})
        self.assertEqual(self.store.my_words(self.sid)["place"], "Sitapur")
        self.assertNotIn("words", [r["kind"] for r in self.store.pending_sync(500)])

    def test_helped_flag_is_uploaded(self):
        self.store.record_attempt(self.sid, "l1_click", True, 3, {"mistakes": 0, "helped": False})
        self.store.record_attempt(self.sid, "l1_drag", True, 2, {"mistakes": 2, "helped": True})
        pays = [json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
                for r in self.store.pending_sync(500) if r["kind"] == "attempt"]
        self.assertEqual([p["helped"] for p in pays], [False, True])

    def test_typing_session_is_recorded_honestly(self):
        from pragya.store import now
        # Nothing typed: nothing saved, nothing synced, no fake speed.
        self.assertIsNone(self.store.add_typing_session(self.sid, {"lines": 0, "chars": 0, "active_seconds": 120}))
        r = self.store.add_typing_session(self.sid, {"source": "gym", "level": "2", "active_seconds": 300, "lines": 12,
                                                     "chars": 300, "errors": 15, "tricky_keys": {"e": 4, "r": 2, "q": 0}})
        # 285 correct characters in 5 minutes = 57 words in 5 minutes = 11.4 wpm, 95% correct
        self.assertEqual((r["wpm"], r["accuracy"], r["tricky_keys"]), (11.4, 95.0, {"e": 4, "r": 2}))
        st = self.store.typing_stats(self.sid, now()[:10])
        self.assertEqual((st["goal_min"], st["today_min"], st["today_sessions"], st["best_wpm"]), (10, 5.0, 1, 11.4))
        self.assertEqual(st["tricky_keys"][:2], ["e", "r"])
        kinds = [x["kind"] for x in self.store.pending_sync(500)]
        self.assertIn("typing", kinds)
        # minutes, wpm and accuracy also land in skill scores (reports and badges use them)
        self.assertEqual([m for m in ("minutes", "wpm", "accuracy") if self.store.skill_history(self.sid, "typing", m, 5)], ["minutes", "wpm", "accuracy"])
        # A typing lesson keeps its speed with the lesson attempt: only the minutes are added here.
        self.store.add_typing_session(self.sid, {"source": "lesson", "level": "l2_name", "active_seconds": 60, "lines": 2, "chars": 40, "errors": 0})
        self.assertEqual(len(self.store.skill_history(self.sid, "typing", "wpm", 10)), 1)
        self.assertEqual(self.store.typing_stats(self.sid, now()[:10])["today_min"], 6.0)
        # Silly numbers are capped
        r2 = self.store.add_typing_session(self.sid, {"active_seconds": 6, "lines": 1, "chars": 5000, "errors": -3})
        self.assertLessEqual(r2["wpm"], 150)

    def test_typing_days_and_weekly_review(self):
        self.store.add_skill(self.sid, "typing", "minutes", 6)
        self.store.add_skill(self.sid, "typing", "minutes", 2)
        self.store.add_skill(self.sid, "typing", "wpm", 9)
        self.store.add_skill(self.sid, "typing", "wpm", 13)
        self.store.add_skill(self.sid, "capstone", "built", 1)
        self.store.log_help(self.sid, "l3_real", 1, "mentor", 4, 90)
        self.store.record_attempt(self.sid, "l1_click", True, 3, {"helped": False})
        self.assertEqual(self.store.typing_days(self.sid), 0)  # 8 minutes: not yet the 10 minutes of the daily goal
        self.store.add_skill(self.sid, "typing", "minutes", 9)
        self.assertEqual(self.store.typing_days(self.sid), 1)
        rows = {r["id"]: r for r in self.store.teacher_week("2000-01-01")}
        r = rows[self.sid]
        self.assertEqual((r["wpm_first"], r["wpm_latest"], r["typing_min_week"]), (9, 13, 17))
        self.assertEqual((r["lessons_week"], r["lessons_alone"], r["stuck_on"], r["capstone"]), (1, 1, ["l3_real"], ["built"]))
        self.store.mentor_review("Good week", 1)
        self.assertEqual(self.store.last_mentor_review()["note"], "Good week")
        self.assertIn("review", [x["kind"] for x in self.store.pending_sync(500)])
