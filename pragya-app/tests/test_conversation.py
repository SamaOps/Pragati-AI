"""Conversation: what children really say, simple Hindi, and how Hindi sentences are spoken."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CONTENT = ROOT / "ui" / "content"

# Words a child who has never used a computer will not understand (spoken alternatives in brackets
# in docs/IMPROVEMENT_PLAN.md). "प्रगति" is her name, so गति is checked as a whole word only.
BOOK_WORDS = ["अभ्यास", "सुरक्षित", "संदेश", "विकल्प", "जानकारी", "पुष्टि", "व्यक्ति", "सामान्य", "उपयोगकर्ता",
              "आवश्यक", "प्रक्रिया", "चयन", "काल्पनिक", "नवीनतम"]

# What children say -> the command Pragati must understand.
PHRASES = [
    ("मुझे समझ नहीं आया", "explain_simpler"), ("samajh nahi aaya", "explain_simpler"),
    ("phir se samjhao", "explain_simpler"), ("aasan bhasha mein batao", "explain_simpler"),
    ("I don't understand", "explain_simpler"), ("example do", "example"), ("उदाहरण दो", "example"),
    ("mujhe nahi pata", "dont_know"), ("पता नहीं", "dont_know"), ("main thak gaya", "tired"),
    ("ab kya karu", "what_now"), ("अब क्या करूँ", "what_now"), ("pichla lesson", "previous_lesson"),
    ("मुझे क्या पूछना चाहिए", "what_to_ask"), ("फिर से बोलो", "repeat"), ("आगे", "next"), ("हाँ", "yes"),
    ("नहीं", "no"), ("मदद करो", "help"), ("मेरी प्रगति", "progress"), ("धीरे बोलो", "slower"),
]


def hindi_lines():
    faq = json.loads((CONTENT / "faq.json").read_text(encoding="utf-8"))
    cur = json.loads((CONTENT / "curriculum.json").read_text(encoding="utf-8"))
    for it in faq["items"]:
        for k in ("a", "simple", "example"):
            if it.get(k):
                yield f"faq:{it['id']}:{k}", it[k]["hi"]
    for lv in cur["levels"]:
        for l in lv["lessons"]:
            for i, st in enumerate(l["steps"]):
                for k in ("say", "simple", "example", "hint", "hint2"):
                    if isinstance(st.get(k), dict) and st[k].get("hi"):
                        yield f"lesson:{l['id']}:{i}:{k}", st[k]["hi"]


class ContentTests(unittest.TestCase):
    def test_every_answer_can_be_explained_again(self):
        faq = json.loads((CONTENT / "faq.json").read_text(encoding="utf-8"))
        for it in faq["items"]:
            for k in ("simple", "example"):
                self.assertTrue(it.get(k, {}).get("hi") and it[k].get("en"), f"{it['id']} has no {k}")

    def test_every_lesson_step_can_be_explained_again(self):
        cur = json.loads((CONTENT / "curriculum.json").read_text(encoding="utf-8"))
        for lv in cur["levels"]:
            for l in lv["lessons"]:
                for i, st in enumerate(l["steps"]):
                    if st["kind"] in ("talk", "quiz"):
                        self.assertTrue(st.get("simple") and st.get("example"), f"{l['id']} step {i}")
                    if st["kind"] == "quiz":
                        self.assertIn("hint2", st, f"{l['id']} step {i}: a second, easier hint")

    def test_every_game_in_a_lesson_exists_and_is_complete(self):
        games = set(re.findall(r"G\.(\w+) = function", (ROOT / "ui" / "js" / "games.js").read_text(encoding="utf-8")))
        cur = json.loads((CONTENT / "curriculum.json").read_text(encoding="utf-8"))
        for lv in cur["levels"]:
            for l in lv["lessons"]:
                for i, st in enumerate(l["steps"]):
                    if st["kind"] != "game":
                        continue
                    where = f"{l['id']} step {i}"
                    self.assertIn(st["game"], games, where)
                    if st["game"] == "match":
                        self.assertGreaterEqual(len(st["pairs"]), 3, where)
                        self.assertTrue(all(p["icon"] and p["label"]["hi"] for p in st["pairs"]), where)
                    if st["game"] == "sort":
                        bins = {b["id"] for b in st["bins"]}
                        self.assertTrue(all(it["bin"] in bins for it in st["items"]), where)
                        self.assertTrue(all(any(it["bin"] == b for it in st["items"]) for b in bins), where)
                    if st["game"] == "order":
                        self.assertGreaterEqual(len(st["steps"]), 3, where)

    def test_no_book_words(self):
        bad = [(where, w) for where, t in hindi_lines() for w in BOOK_WORDS if w in t]
        bad += [(where, "गति") for where, t in hindi_lines() if re.search(r"(?<![ऀ-ॿ])गति", t)]
        self.assertEqual(bad, [])

    def test_old_name_is_gone(self):
        for p in list(CONTENT.glob("*.json")) + list((ROOT / "ui" / "js").glob("*.js")) + [ROOT / "ui" / "index.html"]:
            text = p.read_text(encoding="utf-8")
            self.assertNotIn("प्रज्ञा", text, p.name)
            self.assertIsNone(re.search(r"(?<![.\w])Pragya(?![\w.(])", text), p.name)


class SpeechTests(unittest.TestCase):
    def test_english_words_are_respelled_for_hindi_voice(self):
        from pragya.tts import speakable_hindi

        self.assertEqual(speakable_hindi("Control और S एक साथ दबाओ"), "कंट्रोल और एस एक साथ दबाओ")
        self.assertEqual(speakable_hindi("My Work फ़ोल्डर खोलो"), "माय वर्क फ़ोल्डर खोलो")
        self.assertIn("लर्न डॉट प्रगति", speakable_hindi("learn.pragati लिखो"))
        self.assertEqual(speakable_hindi("बिना अंग्रेज़ी"), "बिना अंग्रेज़ी")

    def test_most_hindi_lines_have_no_english_left_for_the_voice(self):
        from pragya.tts import speakable_hindi

        # «…» is spoken by the English voice (ui/js/voice.js voiceParts), so it stays English on purpose
        left = [(w, t) for w, t in hindi_lines() if re.search(r"[A-Za-z]{2,}", speakable_hindi(re.sub(r"«[^»]*»", "", t)))]
        self.assertLess(len(left), 15, left[:15])  # add words to ui/content/pronounce.json


@unittest.skipUnless(shutil.which("node"), "node not installed")
class CommandTests(unittest.TestCase):
    def test_what_children_say(self):
        js = r"""
const d = require(process.argv[1]);
const norm = s => " " + String(s).toLowerCase().replace(/[^\p{L}\p{M}\p{N}' ]+/gu, " ").replace(/\s+/g, " ").trim() + " ";
const idx = []; for (const it of d.intents) for (const k of ["en","roman","hi"]) for (const p of it[k]||[]) idx.push([norm(p), it.id]);
idx.sort((a, b) => b[0].length - a[0].length);
const m = t => { t = norm(t); if (t.trim().split(" ").length > 7) return null; for (const [p, id] of idx) if (t.includes(p)) return id; return null; };
console.log(JSON.stringify(JSON.parse(process.argv[2]).map(m)));
"""
        # same matcher as P.matchIntent in ui/js/core.js
        core = (ROOT / "ui" / "js" / "core.js").read_text(encoding="utf-8")
        self.assertIn("for (const [p, id] of INTENT_INDEX) if (t.includes(p)) return id;", core)
        out = subprocess.run(["node", "-e", js, str(CONTENT / "intents.json"), json.dumps([p for p, _ in PHRASES])],
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout
        got = json.loads(out)
        wrong = [(p, want, g) for (p, want), g in zip(PHRASES, got) if g != want]
        self.assertEqual(wrong, [])

    def test_swara_hears_hindi_lines_like_the_laptop_voice(self):
        """ui/js/voice.js respells English words in Hindi lines exactly like pragya/tts.py does."""
        from pragya.tts import speakable_hindi

        lines = [t for _, t in hindi_lines()] + ["Ctrl और S दबाओ।", "learn.pragati पर जाओ", "A से शुरू करो"]
        js = r"""
const fs = require("fs"); global.window = {}; global.document = {};
const src = fs.readFileSync(process.argv[1], "utf8").replace("window.PragyaVoice =", "window.__p = setPronounce; window.PragyaVoice =");
eval(src);
window.__p(JSON.parse(fs.readFileSync(process.argv[2], "utf8")));
const lines = JSON.parse(fs.readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(lines.map((t) => window.PragyaVoice.forVoice(t, "hi"))));
"""
        out = subprocess.run(["node", "-e", js, str(ROOT / "ui" / "js" / "voice.js"), str(CONTENT / "pronounce.json")],
                             input=json.dumps(lines), capture_output=True, text=True, encoding="utf-8", check=True).stdout
        wrong = [(t, g, speakable_hindi(t)) for t, g in zip(lines, json.loads(out)) if g != speakable_hindi(t)]
        self.assertEqual(wrong[:5], [])


class DesktopHelperTests(unittest.TestCase):
    def test_explain_again_after_an_answer(self):
        from pragya.agent.brain import Agent

        said = []
        faq = {"text": {"en": "A folder keeps files.", "hi": "फ़ोल्डर में फ़ाइलें रहती हैं।"}, "source": "faq",
               "simple": {"en": "A folder is a box.", "hi": "फ़ोल्डर डिब्बे जैसा है।"},
               "example": {"en": "Like your school bag.", "hi": "बस्ते जैसा।"}}

        class OS:
            def __getattr__(self, n):
                return lambda *a, **k: {}

        a = Agent(CONTENT, OS(), None, lambda m, *a, **k: said.append(m), lambda *_: None, ask=lambda *a, **k: faq)
        a.lang = "hi"
        a.answer("folder kya hai")
        self.assertEqual(a.handle("मुझे समझ नहीं आया"), "explain:simpler")
        self.assertIn("डिब्बे", json.dumps(said[-1], ensure_ascii=False))
        self.assertEqual(a.handle("example do"), "explain:example")
        self.assertIn("बस्ते", json.dumps(said[-1], ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()


class Round2Tests(unittest.TestCase):
    def test_ai_text_a_child_can_hear(self):
        from pragya.llm import plain_reply
        self.assertTrue(plain_reply("कर्सर स्क्रीन पर छोटा तीर है।", "hi"))
        self.assertFalse(plain_reply("क्लिक और डबल-क्लिक को समझें: 1. **क्लिक (Click):** - हाइपरवैना", "hi"))
        self.assertFalse(plain_reply('कुछ जटिलताओं: 1. "कर्सर" शब्द की मू', "hi"))  # cut off
        self.assertFalse(plain_reply("The cursor is an arrow.", "hi"))  # wrong language

    def test_whisper_loops_are_not_heard(self):
        from pragya.stt import whisper_garbage
        self.assertTrue(whisper_garbage("। । । । । । । ।"))
        self.assertTrue(whisper_garbage("ॐ ॐ ॐ ॐ"))
        self.assertFalse(whisper_garbage("notepad kholo."))
        self.assertFalse(whisper_garbage("फ़ोल्डर कैसे बनाते हैं"))

    def test_every_glossary_word_has_simple_and_example(self):
        terms = json.loads((CONTENT / "tech_terms.json").read_text(encoding="utf-8"))["terms"]
        self.assertGreaterEqual(len(terms), 15)
        for t in terms:
            for k in ("say", "simple", "example"):
                self.assertTrue(t[k]["hi"] and t[k]["en"], (t["id"], k))

    def test_missions_are_complete(self):
        missions = json.loads((CONTENT / "agent.json").read_text(encoding="utf-8"))["missions"]
        self.assertGreaterEqual(len(missions), 8)
        for m in missions:
            self.assertTrue(m["goal"]["hi"] and m["hints"], m["id"])
            self.assertIn(m["check"]["type"], ("app_open", "folder_exists", "file_exists", "renamed", "moved"))


class ModelChoiceTests(unittest.TestCase):
    def test_gemma_on_8gb_small_model_on_4gb(self):
        import tempfile
        from pragya.llm import choose_model
        d = Path(tempfile.mkdtemp())
        for n in ("gemma-4-E2B-it-Q4_0.gguf", "qwen2.5-1.5b-instruct-q4_k_m.gguf", "mtp-gemma-4-E2B-it-Q4_0.gguf"):
            (d / n).write_bytes(b"x")
        self.assertEqual(choose_model(d, 8.0).name, "gemma-4-E2B-it-Q4_0.gguf")
        self.assertEqual(choose_model(d, 4.0).name, "qwen2.5-1.5b-instruct-q4_k_m.gguf")
        self.assertEqual(choose_model(d, 16.0, "qwen2.5-1.5b-instruct-q4_k_m.gguf").name, "qwen2.5-1.5b-instruct-q4_k_m.gguf")
        self.assertIsNone(choose_model(d / "missing", 8.0))


class RehearTests(unittest.TestCase):
    def _api(self, again):
        from unittest.mock import MagicMock
        from pragya.api import Api
        api = Api.__new__(Api)
        api._log = lambda *_: None
        api._js = lambda *_: None
        api._stt = MagicMock()
        api._stt.listen.return_value = {"ok": True, "text": "फ़ूए", "conf": 0.24}
        api._stt.rehear.return_value = again
        api._understood = lambda t: t == "हां"
        api._vocab = lambda lang: ["हां"]
        api._command_phrases = lambda lang: []
        return api

    def test_unsure_second_hearing_is_not_turned_into_yes(self):
        self.assertEqual(self._api({"text": "हां", "conf": 0.35}).listen("hi")["text"], "फ़ूए")

    def test_sure_second_hearing_is_used(self):
        self.assertEqual(self._api({"text": "हां", "conf": 0.9}).listen("hi")["text"], "हां")
