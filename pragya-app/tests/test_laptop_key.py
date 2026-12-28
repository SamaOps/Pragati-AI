"""Each laptop's own key, records that must not get lost, and old laptops that must keep working."""
import json
import os
import socket
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pragya.store import Store  # noqa: E402
from pragya.sync import SyncManager  # noqa: E402

SCHOOL = {"udise": "22110100101", "name": "Test School", "district": "Dhamtari", "state": "CG"}


class Resp:
    status = 200

    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class LaptopSideTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = str(Path(d.name) / "a.db")
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.close())
        self.store.assign_school(SCHOOL, "installer")
        self.kid = self.store.create_student("Asha", 6, "hi", "🦁", "never")["id"]
        self.m = SyncManager(self.store, {"sync_url": "http://x/sync", "sync_token": "tok"}, log=lambda *_: None)

    def test_the_key_is_made_once_and_kept(self):
        key = self.store.laptop_key()
        self.assertGreaterEqual(len(key), 40)
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.laptop_key(), key)

    def test_uploads_carry_the_shared_token_and_the_key(self):
        seen = []
        with patch("urllib.request.urlopen", lambda req, timeout=0: seen.append(req) or Resp({"ok": True})):
            self.assertTrue(self.m.sync_once()["ok"])
        self.assertEqual(seen[0].get_header("Authorization"), "Bearer tok")
        self.assertEqual(seen[0].get_header("X-laptop-key"), self.store.laptop_key())
        self.assertNotIn(self.store.laptop_key(), seen[0].data.decode())

    def test_targets_are_sent_again_once_and_only_to_a_server_that_keeps_them(self):
        self.store.lock_day_target(self.kid, "2026-12-29", {"id": "x", "title": "T", "items": []})
        with patch("urllib.request.urlopen", lambda req, timeout=0: Resp({"ok": True})):
            self.m.sync_all()
        self.assertEqual(self.store.sync_stats()["pending"], 0)
        self.store.enqueue_sync("skill", {"student_id": self.kid})
        sent = []

        def new_server(req, timeout=0):
            sent.extend(json.loads(req.data)["events"])
            return Resp({"ok": True, "accepts": ["day_lock"]})
        with patch("urllib.request.urlopen", new_server):
            self.m.sync_all()
            self.store.enqueue_sync("skill", {"student_id": self.kid})
            self.m.sync_all()
        locks = [e for e in sent if e["kind"] == "day_lock"]
        self.assertEqual([(e["payload"]["day"], e["payload"]["plan"]["id"]) for e in locks], [("2026-12-29", "x")])

    def test_only_no_internet_makes_it_look_every_minute(self):
        def fail(err):
            def f(req, timeout=0):
                raise err
            with patch("urllib.request.urlopen", f):
                self.m.sync_once()
            return self.m._offline
        self.assertTrue(fail(urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))))
        self.assertFalse(fail(urllib.error.HTTPError("u", 401, "no", {}, None)))
        self.assertFalse(fail(TimeoutError()))


def load_server(**env):
    """sync-backend/main.py as its own module with these settings; None when fastapi / psycopg are not installed."""
    import importlib.util
    path = Path(__file__).resolve().parents[2] / "sync-backend" / "main.py"
    spec = importlib.util.spec_from_file_location("sync_server_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    base = {"SYNC_TOKEN": "", "SYNC_TOKEN_OLD": "", "REPORT_TOKEN": "", "DATABASE_URL": "", "GITHUB_RELEASE_REPO": ""}
    with patch.dict(os.environ, {**base, **env}):
        try:
            sys.modules[spec.name] = mod  # pydantic looks the module up by name
            spec.loader.exec_module(mod)
        except ImportError as e:
            raise unittest.SkipTest(f"sync-backend not importable: {e}")
    return mod


class ServerRuleTests(unittest.TestCase):
    """No database needed."""

    @classmethod
    def setUpClass(cls):
        cls.m = load_server(SYNC_TOKEN="new-token", SYNC_TOKEN_OLD="old-token", REPORT_TOKEN="old-token")

    def test_both_shared_tokens_work_and_nothing_else(self):
        self.m._check_laptop("Bearer new-token", None, None)
        self.m._check_laptop("Bearer old-token", None, None)
        for bad in (None, "", "Bearer ", "Bearer x", "old-token"):
            with self.assertRaises(self.m.HTTPException):
                self.m._check_laptop(bad, None, None)

    def test_a_laptop_token_can_never_be_the_team_token(self):
        self.assertFalse(self.m._team_ready())

    def test_long_or_missing_text_never_refuses_a_batch(self):
        b = self.m.SyncBatchIn(laptop_id="L", city="x" * 500, school=None, app_version=12, sent_at=None,
                               events=[{"id": 1, "kind": "skill", "payload": "broken"}])
        self.assertEqual((len(b.city), b.school, b.app_version, b.sent_at), (80, "", "12", ""))

    def test_limit_counts_each_name_on_its_own(self):
        lim = self.m._Limit(2, 60)
        self.assertEqual([lim.ok("a"), lim.ok("a"), lim.ok("a"), lim.ok("b")], [True, True, False, True])

    def test_a_month_of_catching_up_stays_under_the_limit(self):
        self.assertGreaterEqual(self.m.SYNC_LIMIT.most, 3 * 200)  # 3 rounds of sync_all (200 batches) in 10 minutes

    def test_csv_cells_are_not_formulas(self):
        self.assertEqual([self.m._cell(x) for x in ("=1+1", "@x", "Asha", -3, None)], ["'=1+1", "'@x", "Asha", -3, ""])


if __name__ == "__main__":
    unittest.main()
