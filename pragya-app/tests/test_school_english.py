"""Class 5-12 school knowledge (ui/content/school.json), the 15-second answer limit, and the Speak English course."""
import json
import re
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pragya import llm  # noqa: E402
from pragya.llm import Helper  # noqa: E402
from pragya.qa import Matcher, fold, fold_kb  # noqa: E402
from pragya.safety import Safety  # noqa: E402

CONTENT = ROOT / "ui" / "content"
SCHOOL = json.loads((CONTENT / "school.json").read_text(encoding="utf-8"))
FAQ = json.loads((CONTENT / "faq.json").read_text(encoding="utf-8"))


def helper():
    return Helper(CONTENT, ROOT / "no-models", ROOT / "no-bin", Safety(CONTENT), log=lambda *_: None)


# What children asked (and what speech recognition wrote) -> the school answer
ASKED = [
    ("बाहरत की राज्दानी क्या है?", "cap_india"),  # the pilot laptop, 13 Dec
    ("भारत की राजधानी क्या है", "cap_india"), ("bihar ki rajdhani kya hai", "cap_bihar"),
    ("uttar pradesh ki rajdhani", "cap_up"), ("चीन की राजधानी", "cap_china"), ("सोने का चिन्ह क्या है", "gold_symbol"),
    ("सबसे बड़ा ग्रह कौन सा है", "largest_planet"), ("भारत का सबसे बड़ा राज्य", "largest_state"),
    ("पानी कितने डिग्री पर उबलता है", "boil"), ("what is the water cycle", "water_cycle"),
    ("prakash sanshleshan kya hai", "photosynthesis"), ("त्रिभुज का क्षेत्रफल", "area_triangle"),
    ("how do we find a percentage", "percentage"), ("noun kya hota hai", "eng_noun"), ("10वीं के बाद क्या करें", "after_10"),
    ("computer kya hai", "computer_what"), ("gandhi ji kaun the", "gandhi"),
]
LAPTOP = ["wifi kya hai", "laptop par paani gir gaya", "window badi kaise karein", "notepad kaise kholte hain",
          "kya computer mein virus aata hai", "keyboard kya hai", "password kya hota hai"]


class SchoolKnowledge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = helper()

    def test_children_s_questions_and_mishearings(self):
        for q, want in ASKED:
            r = self.h.ask(q, "hi", None, "")
            self.assertEqual((r["source"], r.get("id")), ("school", "school:" + want), q)

    def test_every_school_question_finds_its_own_answer(self):
        for it in SCHOOL["items"]:
            for lang in ("en", "hi"):
                r = self.h.ask(it["t"][lang], lang, None, "")
                self.assertTrue(r.get("id") == "school:" + it["id"] or (r["source"] == "school" and r["text"] == it["a"]),
                                (it["t"][lang], r["source"], r.get("id")))

    def test_laptop_questions_keep_their_laptop_answers(self):
        for it in FAQ["items"]:
            for lang in ("en", "hi"):
                self.assertNotEqual(self.h.ask(it["t"][lang], lang, None, "")["source"], "school", it["t"][lang])
        for q in LAPTOP:
            self.assertEqual(self.h.ask(q, "hi", None, "")["source"], "faq", q)

    def test_answers_are_short_and_in_both_languages(self):
        ids = set()
        for it in SCHOOL["items"]:
            self.assertNotIn(it["id"], ids)
            ids.add(it["id"])
            for lang in ("en", "hi"):
                self.assertTrue(it["a"][lang].strip(), it["id"])
                self.assertLessEqual(len(re.split(r"(?<=[.!?।])\s+", it["a"][lang].strip())), 4, it["id"])
            self.assertRegex(it["a"]["hi"], "[ऀ-ॿ]", it["id"])
            self.assertTrue(set(it["need"]) <= set(SCHOOL["syn"]), it["id"])

    def test_sound_alike_spelling(self):
        self.assertEqual(fold("बाहरत की राज्दानी"), fold("भारत की राजधानी"))
        self.assertNotEqual(fold("चिन्ह"), fold("चीन"))
        self.assertEqual(fold("rajdhaani"), fold("rajdhani"))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_same_in_the_browser(self):
        qs = [q for q, _ in ASKED] + LAPTOP + ["चिन्ह", "Bhaarat", "(a+b)²"]
        m = Matcher(fold_kb(SCHOOL))
        py = {"fold": [fold(q) for q in qs], "ids": [(m.match(fold(q))["item"] or {}).get("id") for q in qs]}
        js = subprocess.run(
            ["node", "-e", "const Q=require(process.argv[1]);const k=require(process.argv[2]);const m=Q.build(Q.foldKb(k));"
             "const qs=JSON.parse(process.argv[3]);console.log(JSON.stringify({fold:qs.map(Q.fold),ids:qs.map(q=>{const r=Q.match(m,Q.fold(q));return r.item?r.item.id:null;})}));",
             str(ROOT / "ui" / "js" / "qa.js"), str(CONTENT / "school.json"), json.dumps(qs)],
            capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(js.returncode, 0, js.stderr)
        self.assertEqual(json.loads(js.stdout), py)


class NeverSilent(unittest.TestCase):
    def test_a_slow_ai_gets_an_honest_reply_in_time_and_its_answer_is_kept(self):
        h = helper()
        h.syllabus.warm_up()  # as the app does when it starts
        saved = []
        h.memory = type("M", (), {"find": lambda self, q, l: None, "add": lambda self, *a: saved.append(a)})()
        h.may_answer, h.ready, h._ask_url = True, True, "http://x"

        def slow(question, lang, *a):
            time.sleep(2.5)
            return "late answer"
        h.open_answer = slow
        old = llm.ANSWER_DEADLINE_S
        llm.ANSWER_DEADLINE_S = 1.5
        try:
            t0 = time.monotonic()
            r = h.ask("why is the grass soft today", "en", None, "")
            took = time.monotonic() - t0
        finally:
            llm.ANSWER_DEADLINE_S = old
        self.assertLess(took, 2.2)
        self.assertEqual(r["source"], "none")  # "Sorry, I do not know that yet..." right away
        time.sleep(1.5)
        self.assertEqual(saved and saved[0][:2], ("why is the grass soft today", "late answer"))  # instant next time

    def test_a_quick_ai_answer_is_used(self):
        h = helper()
        h.may_answer, h.ready, h._ask_url = True, True, "http://x"
        h.open_answer = lambda q, lang, *a: "Grass is soft because it is young."
        self.assertEqual(h.ask("why is the grass soft today", "en", None, "")["source"], "ai")


class SpeakEnglish(unittest.TestCase):
    def test_course_level(self):
        cur = json.loads((CONTENT / "curriculum.json").read_text(encoding="utf-8"))
        lv = next(l for l in cur["levels"] if l["id"] == "L9")
        self.assertGreaterEqual(len(lv["lessons"]), 8)
        kinds = {st["kind"] for l in lv["lessons"] for st in l["steps"]}
        self.assertTrue({"talk", "quiz", "game", "speak"} <= kinds)
        for l in lv["lessons"]:
            for st in l["steps"]:
                for k in ("say", "simple", "example", "hint", "hint2"):
                    for part in re.findall(r"«([^»]*)»", (st.get(k) or {}).get("hi", "")):
                        self.assertNotRegex(part, "[ऀ-ॿ]", f"{l['id']}: Hindi inside the English voice")
                if st["kind"] == "speak" and st.get("mode") == "read":
                    self.assertRegex(st["text"], r"^[A-Za-z ,.?!']+$", l["id"])

    def test_english_course_is_not_a_language_switch(self):
        from pragya.agent.brain import ENGLISH_COURSE
        yes = ["english sikhao", "mujhe english bolna sikhna hai", "अंग्रेज़ी बोलना सीखना है", "इंग्लिश सीखनी है", "learn english", "english ka lesson"]
        no = ["english mein bolo", "speak english", "in english", "अंग्रेज़ी में बताओ", "english"]
        self.assertTrue(all(ENGLISH_COURSE.search(t) for t in yes))
        self.assertFalse(any(ENGLISH_COURSE.search(t) for t in no))
        core = (ROOT / "ui" / "js" / "core.js").read_text(encoding="utf-8")
        self.assertIn(ENGLISH_COURSE.pattern.replace("\\\\", "\\")[:40], core.replace("\\\\", "\\"))

    def test_desktop_helper_opens_the_course(self):
        from test_agent import make
        a, *_ = make(Path("/tmp"))
        opened = []
        a.open_lessons = lambda: opened.append(1)
        self.assertEqual(a.handle("english sikhao"), "lessons:english")
        self.assertEqual(opened, [1])
        self.assertEqual(a.handle("english mein bolo"), "lang")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_english_words_get_the_english_voice(self):
        src = (ROOT / "ui" / "js" / "voice.js").read_text(encoding="utf-8")
        start, end = src.index("  function voiceParts("), src.index("  /** Speak one piece in one language")
        lines = ["«Hello» यानी नमस्ते।", "बोलो «My name is» और अपना नाम।", "सिर्फ़ हिंदी।", "«Good morning, Ma'am!»"]
        js = subprocess.run(["node", "-e", src[start:end] + ";console.log(JSON.stringify(JSON.parse(process.argv[1]).map(t=>voiceParts(t,'hi')).concat([voiceParts('«Hi» there','en')])))",
                             json.dumps(lines)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(js.returncode, 0, js.stderr)
        self.assertEqual(json.loads(js.stdout), [
            [["Hello", "en"], ["यानी नमस्ते।", "hi"]],
            [["बोलो", "hi"], ["My name is", "en"], ["और अपना नाम।", "hi"]],
            [["सिर्फ़ हिंदी।", "hi"]],
            [["Good morning, Ma'am!", "en"]],
            [["Hi there", "en"]],
        ])


if __name__ == "__main__":
    unittest.main()
