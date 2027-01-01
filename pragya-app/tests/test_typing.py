"""Typing Skills: the course (ui/content/typing.json) and what is kept of each child's progress."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pragya.store import Store, now  # noqa: E402

COURSE = json.loads((ROOT / "ui" / "content" / "typing.json").read_text(encoding="utf-8"))
LESSONS = [(st, le) for st in COURSE["stages"] for le in st["lessons"]]


class CourseTests(unittest.TestCase):
    def test_every_lesson_has_its_own_id_and_both_languages(self):
        ids = [le["id"] for _, le in LESSONS]
        self.assertEqual(len(ids), len(set(ids)))
        for st, le in LESSONS:
            self.assertTrue(le["t"]["en"] and le["t"]["hi"] and st["t"]["hi"], le["id"])
            self.assertLessEqual(len(le["id"]), 20)

    def test_a_key_lesson_uses_only_keys_already_taught(self):
        learnt, shift = set(" "), False
        for st, le in LESSONS:
            if st["kind"] != "keys":
                continue
            shift = shift or "⇧" in le["keys"]
            learnt |= set(le["keys"]) - {"⇧"}
            for text in le["rows"] + [w[0] for w in le["words"] + le["lines"]]:
                new = set(text.lower() if shift else text) - learnt
                self.assertFalse(new, f"{le['id']}: {text!r} needs {new}")

    def test_what_is_typed_is_on_the_keyboard_and_has_a_meaning(self):
        for st, le in LESSONS:
            pairs = ([(w[1], w[2]) for w in le["words"]] + [(w[3], w[4]) for w in le["words"]] if st["kind"] == "words"
                     else le["lines"] + le.get("words", []))
            for en, hi in pairs:
                self.assertTrue(en.isascii() and en == en.strip() and "  " not in en, (le["id"], en))
                self.assertTrue(hi.strip(), (le["id"], en))
            if st["kind"] == "words":
                for w in le["words"]:
                    self.assertIn(w[1].lower(), w[3].lower(), le["id"])  # the word is in its own sentence

    def test_paragraph_questions_have_one_right_answer(self):
        for st, le in LESSONS:
            if st["kind"] == "paras":
                self.assertIn(le["a"], range(len(le["opts"])), le["id"])
                self.assertEqual(len({o["en"] for o in le["opts"]}), len(le["opts"]), le["id"])


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(str(Path(self.tmp.name) / "t.db"))
        self.sid = self.store.create_student("Asha", 7, "hi", "🦁", "never")["id"]

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_best_result_stays_and_words_are_counted(self):
        self.store.save_typing_course(self.sid, {"lesson": "w1", "stars": 3, "wpm": 14, "accuracy": 97, "words": {"book": 1, "bell": 0}})
        c = self.store.save_typing_course(self.sid, {"lesson": "w1", "stars": 1, "wpm": 9, "accuracy": 80, "words": {"book": -1, "bell": 1}})
        self.assertEqual((c["lessons"]["w1"]["s"], c["lessons"]["w1"]["wpm"], c["lessons"]["w1"]["n"]), (3, 14, 2))
        self.assertEqual(c["words"], {"book": 1, "bell": 2})
        self.store.save_typing_course(self.sid, {"start": "phrases"})
        self.assertEqual(self.store.typing_course(self.sid), {**c, "start": "phrases"})  # nothing else is lost

    def test_reading_a_new_word_does_not_make_the_child_look_slow(self):
        r = self.store.add_typing_session(self.sid, {"active_seconds": 120, "type_seconds": 60, "lines": 5, "chars": 50, "errors": 0})
        self.assertEqual((r["wpm"], r["active_seconds"]), (10.0, 120))
        self.assertEqual(self.store.typing_stats(self.sid, now()[:10])["today_min"], 2.0)


if __name__ == "__main__":
    unittest.main()
