"""The talk never gets stuck between Didi and the child (30 Dec 2026: "7" was typed, she wrote her answer but did not
say it, and the talk stopped, because the mic she had opened for the answer was still open)."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASK, NEXT = "किस क्लास में हो?", "वाह! क्या पसंद है?"


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ConversationTurnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", str(ROOT / "tests" / "orb_turns.mjs"), str(ROOT / "ui" / "js" / "orb.js")],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r.returncode == 0, r.stderr[-1500:]
        cls.r = json.loads(r.stdout.strip().splitlines()[-1])

    def log(self, name):
        return self.r[name]["log"]

    def test_a_typed_answer_gets_a_spoken_reply_and_the_talk_goes_on(self):
        self.assertEqual(self.log("typed"), ["ai:" + ASK, "voice:" + ASK, "mic on", "mic off", "user:7", "sent:7",
                                             "ai:" + NEXT, "voice:" + NEXT, "mic on"])

    def test_the_mic_closes_when_the_child_starts_to_write(self):
        self.assertEqual(self.log("writing")[-1], "mic off"); self.assertEqual(self.r["writing"]["busy"], [])

    def test_answering_before_she_has_finished_does_not_open_the_mic(self):
        self.assertNotIn("mic on", self.log("early"))

    def test_an_answer_that_came_while_the_mic_was_open_is_said_afterwards(self):
        self.assertEqual(self.log("late")[-3:], ["mic on", "ai:" + NEXT, "voice:" + NEXT])

    def test_a_spoken_answer_works_as_before(self):
        self.assertEqual(self.log("spoken")[3:], ["user:7", "ai:" + NEXT, "voice:" + NEXT, "mic on"])

    def test_no_answer_at_all_is_never_silence(self):
        self.assertEqual(len([x for x in self.log("no_answer") if x.startswith("voice:")]), 1)
        self.assertEqual(self.log("answered")[-1], "voice:ठीक है।")  # and no "sorry" after a real answer

    def test_the_lessons_window_closes_a_waiting_mic_too(self):
        core = (ROOT / "ui" / "js" / "core.js").read_text(encoding="utf-8")
        self.assertEqual(core.count("await P.freeMic()"), 3)  # the typing box, the chips, the tool buttons


@unittest.skipUnless(shutil.which("node"), "node not installed")
class NextStepTests(unittest.TestCase):
    """30 Dec 2026: "Next" was tapped while she asked "did you understand?". The mic of the old step then opened, which
    stopped her on the new blackboard, and all its words were written in a rush, without her voice."""

    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", str(ROOT / "tests" / "next_turns.mjs"), str(ROOT / "ui" / "js" / "core.js")],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert r.returncode == 0, r.stderr[-1500:]
        cls.r = json.loads(r.stdout.strip().splitlines()[-1])

    def test_the_old_question_never_stops_the_new_step(self):
        for name in ("next_while_asking", "next_before_new_words", "next_after_mic_tap"):
            log = self.r[name]["log"]
            self.assertEqual(log[-1], "said नया", name)
            self.assertNotIn("mic", log, name)
            self.assertFalse(self.r[name]["yes"], name)  # a "yes" on the new step does not answer the old question

    def test_a_new_line_on_the_same_page_is_not_cut_either(self):
        self.assertEqual(self.r["other_line_on_same_page"]["log"][-1], "said जवाब")

    def test_a_child_who_stays_is_still_listened_to(self):
        self.assertEqual(self.r["stays"]["log"][-1], "mic")
        self.assertTrue(self.r["stays"]["yes"])

    def test_the_board_never_pours_its_words(self):
        chalk = (ROOT / "ui" / "js" / "chalk.js").read_text(encoding="utf-8")
        self.assertIn("rush = words.length - k <= 3", chalk)
        self.assertIn("rush ? 45 : talk ? 190", chalk)


if __name__ == "__main__":
    unittest.main()
