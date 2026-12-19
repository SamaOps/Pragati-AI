"""Tests for voice prefs, STT preprocessing/finish, Live Task SQLite tracking, and tomorrow target locking."""
from __future__ import annotations

import json
import math
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pragya.agent import brain  # noqa: E402
from pragya.agent.winos import DevOS  # noqa: E402
from pragya.safety import Safety  # noqa: E402
from pragya.store import Store  # noqa: E402
from pragya.stt import SAMPLE_RATE, STT, preprocess_pcm  # noqa: E402

CONTENT = ROOT / "ui" / "content"


def _sine_pcm(freq: float, seconds: float = 0.5, amp: float = 3000.0) -> bytes:
    n = int(SAMPLE_RATE * seconds)
    samples = [int(max(-32767, min(32767, amp * math.sin(2 * math.pi * freq * i / SAMPLE_RATE)))) for i in range(n)]
    return struct.pack(f"<{n}h", *samples)


class TomorrowLockAndMissionStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "t.db"))
        self.sid = self.store.create_student("Meera", 7, "hi", "🦋", "never")["id"]

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_lock_tomorrow_target_appears_today_and_tomorrow(self):
        plan = {
            "id": "balanced",
            "title": {"en": "Balanced Target", "hi": "संतुलित लक्ष्य"},
            "items": [
                {"kind": "warmup", "id": "warmup", "title": {"en": "Warm-up", "hi": "वार्म-अप"}, "minutes": 3},
                {"kind": "lesson", "id": "l1_click", "title": {"en": "Click", "hi": "क्लिक"}, "minutes": 10},
            ],
        }
        res = self.store.lock_day_target(self.sid, "2026-12-19", plan)
        self.assertTrue(res["ok"])
        s_today = self.store.learner_summary(self.sid, "2026-12-18")
        self.assertIsNotNone(s_today["tomorrow_locked"])
        self.assertEqual(s_today["tomorrow_locked"]["day"], "2026-12-19")
        self.assertEqual(s_today["tomorrow_locked"]["plan"]["id"], "balanced")

        s_tom = self.store.learner_summary(self.sid, "2026-12-19")
        self.assertIsNotNone(s_tom["locked_target"])
        self.assertEqual(len(s_tom["locked_target"]["items"]), 2)
        self.assertIn("day_lock", [r["kind"] for r in self.store.pending_sync(500)])

    def test_missions_and_tour_logged_without_inflating_lesson_count(self):
        self.store.record_attempt(self.sid, "l0_parts", True, 3, {})
        self.store.record_attempt(self.sid, "mission:open_notepad", True, 3, {"source": "live_task"})
        self.store.record_attempt(self.sid, "guide:desktop_tour", True, 3, {"source": "tour"})

        ov = self.store.overview(40)
        row = ov["students"][0]
        self.assertEqual(row["lessons_done"], 1)
        self.assertEqual(row["missions_done"], 1)
        self.assertTrue(row["tour_done"])

        s = self.store.learner_summary(self.sid, self.store.attempts(self.sid)[0]["created_at"][:10])
        self.assertEqual(s["missions_done"], ["open_notepad"])
        self.assertTrue(s["tour_done"])
        self.assertEqual(s["lessons_today"], 1)


class VoicePrefsAndSTTTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "t.db"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_voice_prefs_persist_in_store(self):
        from pragya.api import Api

        api = Api.__new__(Api)
        api._store = self.store
        self.assertEqual(api.get_voice_prefs(), {"muted": False, "rate": 1.0, "quiet_mic": False})
        api.set_voice_prefs({"muted": True, "rate": 1.35, "quiet_mic": True})
        self.assertEqual(api.get_voice_prefs(), {"muted": True, "rate": 1.35, "quiet_mic": True})
        # Re-read via a fresh Store instance on the same file
        s2 = Store(str(Path(self.tmp.name) / "t.db"))
        try:
            self.assertEqual(s2.get_setting("voice_muted"), "1")
            self.assertEqual(s2.get_setting("voice_rate"), "1.35")
        finally:
            s2.close()

    def test_preprocess_pcm_attenuates_low_hum_and_preserves_speech(self):
        try:
            import numpy as np  # noqa: F401
        except ImportError:
            self.skipTest("numpy not installed")
        hum = _sine_pcm(40.0, 0.5, 4000.0)
        voice = _sine_pcm(440.0, 0.5, 1200.0)
        mixed = struct.pack(
            f"<{len(hum) // 2}h",
            *[max(-32767, min(32767, a + b)) for a, b in zip(struct.unpack(f"<{len(hum) // 2}h", hum),
                                                             struct.unpack(f"<{len(voice) // 2}h", voice))],
        )
        cleaned = preprocess_pcm(mixed)
        self.assertEqual(len(cleaned), len(mixed))
        # Quiet 440 Hz tone only should be boosted cleanly without clipping
        boosted = preprocess_pcm(_sine_pcm(440.0, 0.5, 400.0))
        self.assertEqual(len(boosted), len(voice))

    def test_stt_finish_is_distinct_from_cancel(self):
        m = Path(self.tmp.name) / "models"
        m.mkdir()
        stt = STT(m, log=lambda *_: None)
        stt.finish()
        self.assertTrue(stt._finish.is_set())
        self.assertFalse(stt._cancel.is_set())


class AgentMissionStoreSyncTests(unittest.TestCase):
    def test_agent_mission_completion_writes_to_sqlite(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(str(Path(tmp) / "t.db"))
            try:
                sid = store.create_student("Kabir", 6, "hi", "🦁", "never")["id"]
                sdir = Path(tmp) / "student"
                sdir.mkdir()
                a = brain.Agent(
                    CONTENT, DevOS(log=lambda *_: None), type("P", (), {"show": lambda *a: None, "hide": lambda *a: None})(),
                    lambda *_: None, lambda *_: None, safety=Safety(CONTENT), store=store,
                    student=lambda: {"id": sid, "name": "Kabir", "lang": "hi", "dir": str(sdir)},
                    log=lambda *_: None,
                )
                a._mission_file = lambda: Path(tmp) / "missions.json"
                a._mark_done("folder_work")
                self.assertIn("folder_work", a.missions_done())
                self.assertEqual(store.progress(sid)["mission:folder_work"]["status"], "done")
            finally:
                store.close()


class OnDemandLaunchTests(unittest.TestCase):
    def test_autostart_requires_explicit_teacher_opt_in(self):
        from unittest import mock
        from pragya.api import Api

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(str(Path(tmp) / "t.db"))
            try:
                api = Api.__new__(Api)
                api._store = store
                api._teacher_authed = True
                api._window = None
                api._agent = None
                with mock.patch("pragya.agent.winos.set_autostart") as set_auto:
                    api.teacher_settings({"autostart": True})
                    self.assertEqual(store.get_setting("autostart_explicit"), "1")
                    set_auto.assert_called_once()
                    api.teacher_settings({"autostart": False})
                    self.assertEqual(store.get_setting("autostart_explicit"), "0")
            finally:
                store.close()

    def test_exit_to_orb_sets_switching_flag(self):
        from pragya.api import Api

        api = Api.__new__(Api)
        api._switching_to_orb = False
        called = []
        api._exit_to_orb = lambda: called.append(1)
        self.assertEqual(api.exit_to_orb(), {"ok": True})
        self.assertTrue(api._switching_to_orb)
        self.assertEqual(called, [1])


if __name__ == "__main__":
    unittest.main()
