"""Didi's voice never gets stuck: the engine may die (laptop slept), the sound may be lost, a child may pause at any moment.

The behaviour checks need Node (or PRAGYA_NODE=path to one); they are skipped on a computer without it."""
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
UI = HERE.parent / "ui"
NODE = os.environ.get("PRAGYA_NODE") or shutil.which("node")


class LineIsPreparedTests(unittest.TestCase):
    def test_the_whole_line_and_the_next_one_are_made_ahead(self):
        voice = (UI / "js" / "voice.js").read_text(encoding="utf-8")
        self.assertIn("swara.prepare(", voice)
        self.assertIn("opts.next", voice)
        self.assertIn("next:", (UI / "js" / "chalk.js").read_text(encoding="utf-8"))


@unittest.skipUnless(NODE, "Node is not on this computer")
class NeverStuckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run([NODE, str(HERE / "voice_check.mjs")], capture_output=True, encoding="utf-8", timeout=90)
        if r.returncode or not r.stdout:
            raise AssertionError(r.stderr or "the voice check gave no answer")
        cls.o = json.loads(r.stdout)

    def test_a_dead_engine_is_replaced_and_no_words_are_lost(self):
        o = self.o["engineDied"]
        self.assertEqual(o["r"], "ended")
        self.assertEqual(o["words"], ["पहली लाइन।", "दूसरी लाइन।"])
        self.assertLess(o["ms"], 20000)

    def test_lost_sound_comes_back_or_she_goes_on(self):
        self.assertEqual((self.o["soundBack"]["r"], self.o["soundBack"]["words"]), ("ended", ["तीसरी लाइन।"]))
        self.assertEqual(self.o["soundLost"]["r"], "ended")
        self.assertLess(self.o["soundLost"]["ms"], 10000)

    def test_pause_at_the_first_moment_waits_and_resumes(self):
        self.assertEqual(self.o["playedWhilePaused"], 0)
        self.assertEqual((self.o["resumed"]["r"], self.o["resumed"]["words"]), ("ended", ["पाँचवीं लाइन।"]))

    def test_pieces_are_made_once_and_only_while_wanted(self):
        self.assertEqual(self.o["prepared"], [2, 2])
        self.assertNotIn("दस।", self.o["afterStop"])
        self.assertIn("सात आठ नौ।", self.o["afterStop"])

    def test_a_long_sentence_is_said_in_breaths(self):
        self.assertGreaterEqual(len(self.o["split"]), 3)


if __name__ == "__main__":
    unittest.main()
