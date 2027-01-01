"""The blackboard inside the lessons (ui/js/chalk.js)."""
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "ui"


class ChalkLessonTests(unittest.TestCase):
    def test_the_page_loads_the_player(self):
        html = (UI / "index.html").read_text(encoding="utf-8")
        self.assertIn("js/chalk.js", html)
        self.assertIn("board:", (UI / "js" / "lessons.js").read_text(encoding="utf-8"))

    def test_the_trial_page_is_gone_and_the_lessons_keep_their_board(self):
        read = lambda f: UI.joinpath("js", f).read_text(encoding="utf-8")
        self.assertNotIn("tChalk", read("journey.js")); self.assertNotIn("P.screens.chalk", read("chalk.js"))
        for f in ("P.chalkTalk = ", "P.chalkPoints = ", "P.chalkStep = "):
            self.assertIn(f, read("chalk.js"))

    def test_the_board_writes_by_her_voice(self):
        """Each word on the board waits for the voice, and the footer does not repeat what the board shows."""
        read = lambda *x: UI.joinpath(*x).read_text(encoding="utf-8")
        self.assertIn("export function progress()", read("swara-voice", "swaraVoice.js"))
        self.assertIn("progress: () => spoken", read("js", "voice.js"))
        chalk = read("js", "chalk.js")
        self.assertIn("V.progress()", chalk)
        self.assertIn("caption: opt.onBoard ? LOOK : null", chalk)


if __name__ == "__main__":
    unittest.main()
