"""Clean daily data: real session minutes, safe backups, and the laptop's clock sent with each upload."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pragya.store import IDLE_END_S, Store  # noqa: E402


def ago(seconds: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat(timespec="seconds")


class DataQualityTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = str(Path(self.dir.name) / "pragya.db")
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.kid = self.store.create_student("Asha", 6, "hi", "🦁", "never")["id"]

    def _session_payloads(self):
        return [e["payload"] for e in self.store.pending_sync(500) if e["kind"] == "session"]

    def test_daily_backup_is_made(self):
        self.assertTrue(Path(self.path).with_suffix(".db.bak").is_file())

    def test_idle_time_is_not_counted_as_learning(self):
        sid = self.store.start_session(self.kid)
        self.store._exec("UPDATE sessions SET started_at=?, last_active_at=? WHERE id=?", (ago(3 * 3600), ago(3 * 3600 - 600), sid))
        self.store.end_session(sid)  # logged out 3 hours after starting, but nothing happened after 10 minutes
        self.assertEqual(self._session_payloads()[-1]["duration_s"], 600)

    def test_an_active_session_keeps_its_real_length(self):
        sid = self.store.start_session(self.kid)
        self.store._exec("UPDATE sessions SET started_at=?, last_active_at=? WHERE id=?", (ago(1200), ago(60), sid))
        self.store.end_session(sid)
        self.assertGreaterEqual(self._session_payloads()[-1]["duration_s"], 1199)
        self.assertGreater(IDLE_END_S, 60)

    def test_typing_help_and_logs_keep_the_session_going(self):
        sid = self.store.start_session(self.kid)
        self.store._exec("UPDATE sessions SET started_at=?, last_active_at=? WHERE id=?", (ago(3600), ago(3600), sid))
        self.store.log_help(self.kid, "l1_a", 1, "hint", 1, 12)
        last = self.store._all("SELECT last_active_at FROM sessions WHERE id=?", (sid,))[0]["last_active_at"]
        self.assertGreater(last, ago(30))
        self.store._exec("UPDATE sessions SET last_active_at=? WHERE id=?", (ago(3600), sid))
        self.store.log(self.kid, "speaking", {})
        last = self.store._all("SELECT last_active_at FROM sessions WHERE id=?", (sid,))[0]["last_active_at"]
        self.assertGreater(last, ago(30))

    def test_restored_backup_never_reuses_record_numbers(self):
        """After a broken database is replaced by yesterday's backup, new records must get new numbers:
        the server keeps one record per number and would drop or overwrite them."""
        before = max(e["id"] for e in self.store.pending_sync(500))
        sess = self.store.start_session(self.kid)
        self.store.close()
        with open(self.path, "r+b") as f:  # break the database file
            f.seek(0)
            f.write(b"\0" * 4096)
        store = Store(self.path)
        self.addCleanup(store.close)
        new = store.enqueue_sync("badge", {"student_id": self.kid, "badge_id": "x"})
        self.assertGreater(new, before + 999_999)
        self.assertGreater(store.start_session(self.kid), sess + 999_999)

    def test_upload_carries_the_laptop_clock(self):
        from pragya.sync import SyncManager

        self.store.set_setting("school_setup_done", "1")
        sent = {}

        class Resp:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): pass

        def fake(req, timeout):
            sent.update(json.loads(req.data))
            return Resp()

        with patch("urllib.request.urlopen", fake):
            SyncManager(self.store, {"sync_url": "http://x/sync"}, log=lambda *_: None).sync_once()
        when = datetime.fromisoformat(sent["sent_at"])
        self.assertLess(abs((datetime.now(timezone.utc) - when).total_seconds()), 60)


class ServerCleaningTests(unittest.TestCase):
    """The server's date cleaning and daily rows (pure functions: no database needed)."""

    @classmethod
    def setUpClass(cls):
        backend = Path(__file__).resolve().parents[2] / "sync-backend"
        try:
            sys.path.insert(0, str(backend))
            import main  # noqa: F401
        except ImportError as e:  # fastapi / psycopg not installed here
            raise unittest.SkipTest(f"sync-backend not importable: {e}")
        finally:
            sys.path.remove(str(backend))
        cls.m = sys.modules["main"]

    def batch(self, sent_at=""):
        return self.m.SyncBatchIn(laptop_id="L1", sent_at=sent_at)

    def test_real_dates_are_kept(self):
        t = ago(3600)
        self.assertEqual(datetime.fromisoformat(self.m._clean_ts(t, None)), datetime.fromisoformat(t))

    def test_a_laptop_stuck_in_2009_is_moved_to_the_right_day(self):
        wrong_now = datetime(2009, 1, 1, 10, 0, tzinfo=timezone.utc)
        skew = self.m._clock_skew(self.batch(wrong_now.isoformat()))
        fixed = datetime.fromisoformat(self.m._clean_ts((wrong_now - timedelta(hours=2)).isoformat(), skew))
        self.assertLess(abs(fixed - (datetime.now(timezone.utc) - timedelta(hours=2))), timedelta(minutes=1))

    def test_impossible_dates_fall_back_and_text_is_ignored(self):
        self.assertEqual(self.m._clean_ts("2009-01-01T00:00:00+00:00", None), "")
        self.assertEqual(self.m._clean_ts("2099-01-01T00:00:00+00:00", None), "")
        self.assertEqual(self.m._clean_ts("yesterday", None), "")
        self.assertIsNone(self.m._clock_skew(self.batch(ago(30))))  # a right clock is left alone
        self.assertIsNone(self.m._clock_skew(self.batch("")))       # older laptops send no clock

    def test_a_good_date_is_not_moved_by_a_clock_that_went_wrong_later(self):
        t = ago(7200)
        skew = self.m._clock_skew(self.batch("2009-01-01T00:00:00+00:00"))
        self.assertEqual(datetime.fromisoformat(self.m._clean_ts(t, skew)), datetime.fromisoformat(t))

    def test_setup_days_show_in_daily_rows(self):
        daily = [{"day": "2026-12-16", "udise": "A", "laptops_used": 2, "students_active": 3, "sessions": 4,
                  "minutes": 50, "attempts": 9, "lessons_passed": 5}]
        out = self.m._merge_daily(daily, [{"day": "2026-12-17", "udise": "A", "new_students": 60}],
                                  [{"day": "2026-12-17", "udise": "A", "laptops_setup": 60},
                                   {"day": "2026-12-16", "udise": "A", "laptops_setup": 1}])
        self.assertEqual([(d["day"], d["new_students"], d["laptops_setup"], d["sessions"]) for d in out],
                         [("2026-12-17", 60, 60, 0), ("2026-12-16", 0, 1, 4)])


if __name__ == "__main__":
    unittest.main()
