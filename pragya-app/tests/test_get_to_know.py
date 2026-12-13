"""After hello, Computer Didi gets to know the child: name, class, hobby, dream; then offers what to do."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pragya.chat import Chat  # noqa: E402
from test_agent import make  # noqa: E402


def agent():
    a, *_ = make(Path("/tmp"))
    a.chat = Chat(ROOT / "ui" / "content")
    said = []
    a.say = lambda m, **k: said.append(m)
    a.student = lambda: None
    return a, said


class GetToKnow(unittest.TestCase):
    def talk(self, lines):
        a, said = agent()
        out = []
        for t in lines:
            said.clear()
            out.append((a.handle(t), said[-1]["hi"] if said else ""))
        return out

    def test_full_first_meeting(self):
        out = self.talk(["Hi.", "Ganesh", "main 7 class mein hoon", "cricket", "doctor", "hello didi"])
        self.assertEqual([k for k, _ in out], ["hello:get_to_know:name", "chat:my_name", "chat:class:0", "chat:interest:0", "chat:dream:0", "hello:get_to_know:done"])
        self.assertIn("नाम क्या है", out[0][1])
        self.assertIn("Ganesh", out[1][1]); self.assertIn("क्लास", out[1][1])
        self.assertIn("क्या बनना चाहते", out[3][1])
        self.assertIn("आज क्या करें", out[4][1])
        self.assertNotIn("मैं कंप्यूटर दीदी हूँ", out[5][1])  # no second self-introduction

    def test_child_does_not_want_to_tell_the_name(self):
        out = self.talk(["namaste", "nahi bataungi", "8"])
        self.assertEqual(out[1][0], "chat:get_to_know:no_name")
        self.assertIn("क्लास", out[1][1])
        self.assertEqual(out[2][0], "chat:class:0")

    def test_commands_still_work_mid_conversation(self):
        out = self.talk(["hi", "notepad kholo"])
        self.assertEqual(out[1][0], "open")

    def test_name_from_profile_is_not_asked(self):
        a, said = agent()
        a.student = lambda: {"id": "s1", "name": "Riya", "lang": "hi", "dir": "/tmp"}
        self.assertEqual(a.handle("hi"), "hello:get_to_know:class")
        self.assertIn("Riya", said[-1]["hi"])

    def test_window_opening_starts_the_conversation(self):
        a, said = agent()
        intro = a.intro_message(True)
        self.assertIn("नाम क्या है", intro["hi"])
        self.assertIn("What is your name", intro["en"])
        self.assertEqual(a.handle("Ganesh"), "chat:my_name")  # just the name, as an answer to her question
        a2, _ = agent()
        a2.student = lambda: {"id": "s1", "name": "Riya", "lang": "hi", "dir": "/tmp"}
        intro = a2.intro_message(True)
        self.assertIn("Riya", intro["hi"]); self.assertIn("क्लास", intro["hi"])
        self.assertEqual(a2.handle("8"), "chat:class:0")

    def test_a_slow_answer_still_counts(self):
        a, said = agent()
        a.intro_message(True)
        a.chat.clock = lambda t=[0]: 200.0 + __import__("time").monotonic()  # over 3 minutes later
        self.assertEqual(a.handle("Ganesh"), "chat:my_name")


if __name__ == "__main__":
    unittest.main()
