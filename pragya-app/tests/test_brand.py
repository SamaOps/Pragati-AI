"""Didi's name is written once (ui/js/brand.js). Screens, voice, lesson content and Python all follow it."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from pragya import brand
from pragya.ai_memory import AiMemory
from pragya.answers import ApprovedAnswers
from pragya.chat import Chat

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
OLD = re.compile(r"\bAI Didi\b|AI दीदी|एआई दीदी|Computer Didi|कंप्यूटर दीदी", re.I)
# The words a child may still say for her: matched, never shown.
HEARD = {"hello computer didi", "hello ai didi", "हेलो कंप्यूटर दीदी", "हेलो एआई दीदी", "नमस्ते कंप्यूटर दीदी", "नमस्ते एआई दीदी",
         "ai didi", "computer didi"}


def texts(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if not str(k).startswith("_"):
                yield from texts(k, path)
                yield from texts(v, f"{path}/{k}")
    elif isinstance(o, list):
        for v in o:
            yield from texts(v, path)
    elif isinstance(o, str):
        yield path, o


class OneNameTests(unittest.TestCase):
    def test_the_name_is_read_from_the_page(self):
        self.assertTrue(brand.EN and brand.HI and brand.OLD)
        self.assertIn(brand.EN.lower(), brand.CALLS)
        for page in ("index.html", "orb.html"):
            html = (UI / page).read_text(encoding="utf-8")
            self.assertLess(html.index("js/brand.js"), html.index("js/mascot.js"), page)

    def test_no_old_or_fixed_name_is_shown(self):
        for f in (UI / "content").glob("*.json"):
            raw = json.loads(f.read_text(encoding="utf-8"))
            for path, t in texts(raw):
                if t.lower() in HEARD or "/words" in path and f.name == "pronounce.json":
                    continue
                self.assertIsNone(OLD.search(t), f"{f.name}{path}: {t}")
                self.assertNotIn(brand.EN, t, f"{f.name}{path}: write {{didi_en}}")
            if f.name not in ("chat.json", "faq.json", "tech_terms.json", "voice.json", "pronounce.json"):
                self.assertNotIn("{didi_", f.read_text(encoding="utf-8"), f"{f.name} is not filled when it is read")
        for f in [*(UI / "js").glob("*.js"), UI / "index.html", UI / "orb.html"]:
            if f.name == "brand.js":
                continue
            code = re.sub(r"/\*.*?\*/|//[^\n]*", "", f.read_text(encoding="utf-8"), flags=re.S)
            self.assertIsNone(OLD.search(code), f.name)
            self.assertNotIn(brand.EN, code, f.name)

    def test_names_that_updates_and_saved_work_need_are_unchanged(self):
        iss = (ROOT / "tools" / "installer" / "pragati.iss").read_text(encoding="utf-8-sig")
        self.assertIn("Pragati.exe", iss)
        self.assertIn("ComputerDidiSetup", iss)
        self.assertIn("AppId={{6B0F2C7E-6A3B-4C55-9B7E-5D1A2F9C3E11}", iss)
        self.assertIn(r"DefaultDirName={localappdata}\Programs\Pragati", iss)

    def test_the_shortcut_has_her_name_and_the_old_one_is_removed(self):
        iss = (ROOT / "tools" / "installer" / "pragati.iss").read_text(encoding="utf-8-sig")
        self.assertIn(f'#define DidiName "{brand.EN}"', iss)
        part = {s.split("]")[0]: s for s in re.split(r"(?m)^\[", iss)}
        self.assertEqual(part["Icons"].count(r"\{#DidiName}"), 3)
        for old in ("Pragati AI", "Computer Didi"):  # else a laptop that updates shows two shortcuts
            self.assertIn(rf'Type: files; Name: "{{userdesktop}}\{old}.lnk"', part["InstallDelete"])
            self.assertIn(rf'Type: filesandordirs; Name: "{{userprograms}}\{old}"', part["InstallDelete"])


class SavedAnswersTests(unittest.TestCase):
    def test_an_answer_saved_with_an_old_name_shows_the_new_one(self):
        with tempfile.TemporaryDirectory() as t:
            m = AiMemory(Path(t) / "a.json")
            m.add("who made this laptop teacher", "I am AI Didi.", "en")
            self.assertEqual(m.find("who made this laptop teacher", "en")["a"], f"I am {brand.EN}.")
            self.assertIn("AI Didi", (Path(t) / "a.json").read_text(encoding="utf-8"))  # the saved file is not touched
            a = ApprovedAnswers(Path(t) / "b.json")
            a.save({"version": "1", "items": [{"key": "bluetooth speaker jodna", "a": {"en": "Ask AI Didi.", "hi": "AI दीदी से पूछो।"}}]})
            self.assertEqual(a.match("bluetooth speaker jodna")["a"], {"en": f"Ask {brand.EN}.", "hi": f"{brand.HI} से पूछो।"})

    def test_ordinary_words_are_left_alone(self):
        for t in ("AI is a program.", "मेरी दीदी स्कूल जाती है।", "Computer science"):
            self.assertEqual(brand.renew(t), t)


class HerNameIsNotTheChildsNameTests(unittest.TestCase):
    def test_calling_her_when_she_asks_the_name(self):
        for call in (brand.EN, brand.HI, f"hello {brand.EN}", f"नमस्ते {brand.HI}", f"Hi {brand.EN}!", "AI Didi", *brand.CALLS):
            c = Chat(UI / "content")
            c.greet("s", "", intro=True)  # "... what is your name?"
            c.reply(call, "", "s")
            self.assertEqual(c._names.get("s", ""), "", call)

    def test_a_child_called_sama_is_still_heard(self):
        c = Chat(UI / "content")
        c.greet("s", "", intro=True)
        c.reply("my name is Sama", "", "s")
        self.assertEqual(c._names.get("s"), "Sama")


if __name__ == "__main__":
    unittest.main()
