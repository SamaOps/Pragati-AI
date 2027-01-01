"""Home: the welcome is said once a day to each child; after that she says what is left of today's plan.
And started from source, the windows carry Didi's icon, not Python's."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pragya import main
from pragya.api import Api
from pragya.store import open_store

ROOT = Path(__file__).resolve().parent.parent


class GreetedTodayTests(unittest.TestCase):
    def test_kept_for_the_day_also_after_a_restart(self):
        with tempfile.TemporaryDirectory() as d:
            day = ["2026-12-30"]
            store = open_store(Path(d))
            api = Api.__new__(Api)
            api._store, api._today = store, lambda: day[0]
            a, b = (store.create_student(n, 5, "hi", "🦁", "never")["id"] for n in ("Asha", "Ravi"))
            greeted = lambda sid: api.learner_summary(sid)["greeted_today"]
            self.assertFalse(greeted(a))
            self.assertTrue(api.mark_greeted(a)["ok"])
            self.assertTrue(greeted(a))
            self.assertFalse(greeted(b))  # the next child on this laptop is welcomed too
            day[0] = "2026-12-31"
            self.assertFalse(greeted(a))
            self.assertFalse(api.mark_greeted("nobody")["ok"])
            store.db.close()


@unittest.skipUnless(shutil.which("node"), "node not installed")
class HomeLineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", str(ROOT / "tests" / "home_line.mjs"), str(ROOT / "ui" / "js" / "didi.js")],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r.returncode == 0, r.stderr[-1500:]
        cls.r = json.loads(r.stdout.strip().splitlines()[-1])

    def test_welcome_once_a_day_for_each_child(self):
        r = self.r
        self.assertEqual((r["first"], r["other"], r["nextDay"], r["afterRestart"]), ([True, False], True, True, False))
        self.assertEqual(r["marked"], ["s1", "s2", "s1"])

    def test_she_names_the_step_that_is_waiting(self):
        self.assertTrue(all("वार्म" in x for x in self.r["start"]))
        self.assertTrue(all("पाठ" in x and "वार्म" not in x for x in self.r["mid"]))
        self.assertTrue(all("4 मिनट की टाइपिंग" in x and "4 minutes" in x for x in self.r["last"]))

    def test_not_the_same_words_twice_and_nothing_left_unfilled(self):
        for k in ("start", "mid", "last", "over", "locked"):
            self.assertNotEqual(self.r[k][0], self.r[k][1], k)
            self.assertFalse([x for x in self.r[k] if "undefined" in x or "NaN" in x or "फिर से स्वागत" in x], k)


class SourceIconTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_from_source_the_icon_is_given_and_the_exe_keeps_its_own(self):
        import ctypes
        with mock.patch.object(ctypes, "windll", SimpleNamespace(shell32=mock.Mock())) as w:
            self.assertTrue(Path(main._source_icon()).is_file())
            w.shell32.SetCurrentProcessExplicitAppUserModelID.assert_called_once()
            with mock.patch.object(sys, "frozen", True, create=True):
                self.assertIsNone(main._source_icon())


if __name__ == "__main__":
    unittest.main()
