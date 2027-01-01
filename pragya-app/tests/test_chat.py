"""Pragati didi's everyday talk (ui/content/chat.json): Computer Didi's manner, follow-up questions,
no command or answer-bank question taken over, and the Python and browser versions agree."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pragya import brand  # noqa: E402
from pragya.chat import Chat  # noqa: E402
from pragya.llm import Helper  # noqa: E402
from pragya.safety import Safety  # noqa: E402
from test_agent import make  # noqa: E402

CONTENT = ROOT / "ui" / "content"
DATA = brand.load(CONTENT / "chat.json")


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


def chat():
    clock = Clock()
    return Chat(CONTENT, clock=clock), clock


def rid(r):
    return r and r["id"]


class Content(unittest.TestCase):
    def test_every_reply_has_hindi_and_english_and_is_short(self):
        safety = Safety(CONTENT)
        says = [m["say"] for m in DATA["moments"]] + [m["say_noname"] for m in DATA["moments"] if "say_noname" in m]
        for f in DATA["follow"].values():
            says += [a["say"] for a in f["answers"]] + ([f["else"]] if "else" in f else [])
        for say in says:
            self.assertEqual(len(say["hi"]) >= 1 and len(say["en"]) >= 1, True, say)
            for lang in ("hi", "en"):
                for line in say[lang]:
                    plain = line.replace("{name}", "Riya").replace("{goal}", "type your name.")
                    self.assertTrue(safety.check_output(plain, max_sentences=5), plain)
                    self.assertLessEqual(len(plain), 260, plain)
                    if lang == "hi":
                        self.assertTrue(re.search(r"[ऀ-ॿ]", line), line)

    def test_no_wrong_word_and_the_promises_from_the_script(self):
        text = json.dumps(DATA, ensure_ascii=False)
        for bad in ("गलत है", "Wrong!", "you should know"):
            self.assertNotIn(bad, text)
        for promise in ("लैपटॉप खराब नहीं होगा", "मैं भी", "try करोगे", "कल मिलते हैं", "मेंटर"):
            self.assertIn(promise, text)


class Matching(unittest.TestCase):
    def test_feelings_and_questions_about_didi(self):
        c, _ = chat()
        cases = {
            "didi mujhe dar lag raha hai": "scared", "laptop kharab to nahi hoga?": "scared",
            "मुझे डर लग रहा है": "scared", "bahut mushkil hai": "hard", "मुझसे नहीं होगा": "hard",
            "main thak gaya": "tired", "bore ho raha hai": "bored", "tum kaun ho": "who_are_you",
            "आप कौन हो": "who_are_you", "kya tum robot ho": "are_you_real", "galti ho gayi": "mistake",
            "mera homework kar do": "do_it_for_me", "joke sunao": "joke", "kahani sunao": "story",
            "maza aa gaya": "happy", "main udaas hoon": "sad", "bye didi": "bye", "how are you": "how_are_you",
            "कैसी हो दीदी": "how_are_you", "मैं सीख पाऊँगा?": "can_i_learn", "मैं सीख पाऊंगा?": "can_i_learn",
        }
        for text, want in cases.items():
            self.assertEqual(rid(c.reply(text, "Riya", text)), want, text)

    def test_real_questions_are_left_to_the_answer_bank(self):
        c, _ = chat()
        for q in ("wifi kya hai", "folder kaise banate hain", "what is a browser", "पासवर्ड क्या होता है",
                  "save kaise karte hain", "notepad kholo", "screenshot kaise lete hain",
                  "ek bahut lamba sawal hai jo chhote baat cheet wale shabdon se bilkul alag hai aur bahut lamba bhi"):
            self.assertIsNone(c.reply(q, "Riya"), q)

    def test_answer_bank_questions_only_small_talk_is_shared(self):
        c, _ = chat()
        faq = json.loads((CONTENT / "faq.json").read_text(encoding="utf-8"))
        small = {"hello", "thanks", "bye", "how_are_you", "who_are_you", "your_name", "robot", "joke"}
        for it in faq["items"]:
            for lang in ("en", "hi"):
                if c.match(it["t"][lang], "x"):
                    self.assertIn(it["id"], small, it["t"][lang])

    def test_name_goal_and_no_name(self):
        c, _ = chat()
        r = c.reply("bye", "Riya")
        self.assertIn("Riya", r["text"]["hi"])
        self.assertIn(DATA["goals"][0]["hi"], r["text"]["hi"])
        r2 = c.reply("bye", "")
        self.assertNotIn("{", r2["text"]["en"])
        self.assertNotIn(" ,", r2["text"]["en"])
        self.assertIn(DATA["goals"][1]["en"], r2["text"]["en"])  # a new goal each time
        self.assertIn("What is your name", c.reply("tumhara naam kya hai", "")["text"]["en"])

    def test_dreams_and_interests_direct_and_as_follow_up(self):
        c, clock = chat()
        self.assertEqual(rid(c.reply("mujhe doctor banna hai", "Riya")), "dream:0")
        self.assertEqual(rid(c.reply("मुझे पुलिस बनना है", "Riya")), "dream:2")
        self.assertEqual(rid(c.reply("mujhe drawing pasand hai", "Riya")), "interest:1")
        self.assertEqual(rid(c.reply("doctor", "Riya")), "dream:0")  # after the hobby, didi asked about the dream
        self.assertEqual(rid(c.reply("doctor", "Riya", "fresh")), None)  # a bare word with no question asked
        self.assertEqual(rid(c.reply("chalo baat karo", "Riya", "s")), "talk")  # asks the dream question
        self.assertEqual(rid(c.reply("doctor", "Riya", "s")), "dream:0")
        self.assertEqual(rid(c.reply("baat karo", "Riya", "s")), "talk")  # now asks what they like
        self.assertEqual(rid(c.reply("cricket", "Riya", "s")), "interest:0")
        c.reply("kuch bolo", "Riya", "s")  # asks about school today: any short answer is welcome
        self.assertEqual(rid(c.reply("maths padhi aur khela", "Riya", "s")), "day:else")
        c.reply("kaise ho", "Riya", "s")
        self.assertEqual(rid(c.reply("theek nahi", "Riya", "s")), "feeling:1")
        self.assertIn("मेंटर", c.reply("kaise ho", "Riya", "s") and c.reply("theek nahi hoon", "Riya", "s")["text"]["hi"])
        c.reply("kaise ho", "Riya", "s")
        clock.t += 200  # too late: not an answer any more
        self.assertIsNone(c.reply("theek hoon", "Riya", "s"))

    def test_stuck_three_times_brings_the_mentor(self):
        c, clock = chat()
        self.assertNotIn("मेंटर", c.reply("mushkil hai", "Riya")["text"]["hi"])
        clock.t += 60
        self.assertNotIn("मेंटर", c.reply("nahi ho raha", "Riya")["text"]["hi"])
        clock.t += 60
        self.assertIn("मेंटर", c.reply("mujhse nahi hoga", "Riya")["text"]["hi"])
        self.assertIn("मेंटर", c.reply("main udaas hoon", "Riya")["text"]["hi"])  # sad: always the mentor

    def test_replies_take_turns(self):
        c, _ = chat()
        a = c.reply("joke sunao", "Riya")["text"]["hi"]
        b = c.reply("joke sunao", "Riya")["text"]["hi"]
        self.assertNotEqual(a, b)


class Wiring(unittest.TestCase):
    def test_desktop_helper_talks_but_commands_still_win(self):
        a, os_, *_, said, ui, _ = make(Path("/tmp"))
        a.chat = Chat(CONTENT)
        self.assertEqual(a.handle("notepad kholo"), "open")
        self.assertEqual(a.handle("mujhe dar lag raha hai"), "chat:scared")
        self.assertIn("नहीं होगा", said[-1]["hi"])
        self.assertEqual(a.handle("kaise ho didi"), "chat:how_are_you")
        self.assertEqual(a.handle("main theek hoon"), "chat:feeling:0")
        self.assertTrue(a.handle("wifi kya hai").startswith("answer"))
        self.assertTrue(a.handle("namaste").startswith("hello"))
        self.assertIn("Riya", said[-1]["hi"])  # greets by name
        for call in ("Sama Didi!", "समा दीदी", "AI Didi!", "एआई दीदी", "AI दीदी", "Computer Didi!", "कंप्यूटर दीदी", "didi"):
            self.assertTrue(a.handle(call).startswith("hello"), call)
        self.assertEqual(a.handle("computer didi, notepad kholo"), "open")
        self.assertEqual(a.handle("sama didi, notepad kholo"), "open")
        self.assertEqual(a.handle("समा दीदी तुम कौन हो"), "chat:who_are_you")
        self.assertEqual(a.handle("कंप्यूटर दीदी तुम कौन हो"), "chat:who_are_you")

    def test_lessons_ask_answers_small_talk_before_the_answer_bank(self):
        h = Helper(CONTENT, ROOT / "no-models", ROOT / "no-bin", Safety(CONTENT), log=lambda *_: None)
        r = h.ask("didi mujhe dar lag raha hai", "hi", None, "", name="Riya")
        self.assertEqual((r["source"], r["id"]), ("chat", "scared"))
        self.assertEqual(h.ask("wifi kya hai", "hi", None, "")["source"], "faq")
        self.assertEqual(h.ask("mera password 1234 hai", "hi", None, "")["id"], "secret")
        self.assertEqual(h.ask("mera phone number 98765 hai", "hi", None, "")["source"], "safety")
        self.assertNotEqual(h.ask("password bhool gaya", "hi", None, "")["source"], "chat")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SameInBrowser(unittest.TestCase):
    def test_python_and_js_agree(self):
        lines = ["didi mujhe dar lag raha hai", "bahut mushkil hai", "tum kaun ho", "mujhe doctor banna hai",
                 "mujhe drawing pasand hai", "wifi kya hai", "baat karo", "doctor", "kaise ho", "theek nahi",
                 "joke sunao", "joke sunao", "bye", "मैं सीख पाऊँगा", "notepad kholo", "galti ho gayi", "kuch bolo",
                 "school mein khela"]
        c, _ = chat()
        py = [rid(c.reply(t, "Riya", "s")) for t in lines]
        js = subprocess.run(
            ["node", "-e", "const C=require(process.argv[1]);const d=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8').split('{didi_en}').join(process.argv[process.argv.length-2]).split('{didi_hi}').join(process.argv[process.argv.length-1]));"
             "const c=C.build(d,()=>0);const out=JSON.parse(process.argv[3]).map(t=>{const r=C.reply(c,t,'Riya','s');return r&&r.id;});"
             "console.log(JSON.stringify(out));",
             str(ROOT / "ui" / "js" / "chat.js"), str(CONTENT / "chat.json"), json.dumps(lines), brand.EN, brand.HI],
            capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(js.returncode, 0, js.stderr)
        self.assertEqual(json.loads(js.stdout), py)


NAME_LINES = {
    "Hi, my name is Ganesh.": "Ganesh", "mera naam Ganesh hai": "Ganesh", "मेरा नाम गणेश है": "गणेश",
    "main Riya hoon": "Riya", "मैं गणेश हूँ": "गणेश", "I am Aman": "Aman", "I'm Pooja": "Pooja",
    "hello didi, myself Rahul": "Rahul", "main Krishna hoon": "Krishna",
    "main theek hoon": "", "i am tired": "", "main udaas hoon": "", "main doctor hoon": "", "i am in class 6": "",
    "main padh raha hoon": "", "tumhara naam kya hai": "", "mera naam kya hai": "", "मैं ठीक हूँ": "",
    "my name is computer": "", "i am happy": "", "main doctor banna chahti hoon": "", "main 6 class mein hoon": "", "main school mein hoon": "",
}


class ChildSaysTheirName(unittest.TestCase):
    def test_name_is_found_only_when_it_is_a_name(self):
        c, _ = chat()
        for line, name in NAME_LINES.items():
            self.assertEqual(c.find_name(line), name, line)

    def test_a_real_conversation_after_the_name(self):
        c, _ = chat()
        r = c.reply("Hi, my name is Ganesh.", "", "g1:desktop")
        self.assertEqual(r["id"], "my_name")
        self.assertIn("Ganesh", r["text"]["hi"])
        self.assertIn("क्लास", r["text"]["hi"])  # asks the next question
        self.assertEqual(rid(c.reply("class 6", "", "g1:desktop")), "class:0")
        self.assertEqual(rid(c.reply("cricket", "", "g1:desktop")), "interest:0")
        self.assertEqual(c.name_for("g1:lessons"), "Ganesh")  # the lessons window knows it too
        self.assertIn("Ganesh", c.reply("bye didi", "", "g1:lessons")["text"]["hi"])
        self.assertEqual(c.name_for("other:desktop"), "")  # another child does not

    def test_desktop_helper_remembers_the_name(self):
        a, *_, said, ui, _ = make(Path("/tmp"))
        a.chat = Chat(CONTENT)
        a.student = lambda: None
        self.assertEqual(a.handle("Hi, my name is Ganesh."), "chat:my_name")
        self.assertIn("Ganesh", said[-1]["hi"])
        self.assertEqual(a.handle("main 6 class mein hoon"), "chat:class:0")  # an answer, not "open Lessons"
        self.assertEqual(a.handle("notepad kholo"), "open")  # commands still work while didi waits for an answer
        self.assertTrue(a.handle("namaste").startswith("hello"))
        self.assertIn("Ganesh", said[-1]["hi"])
        self.assertEqual(a.chat.find_name("main 6 class mein hoon"), "")

    def test_lessons_ask_uses_the_told_name(self):
        h = Helper(CONTENT, ROOT / "no-models", ROOT / "no-bin", Safety(CONTENT), log=lambda *_: None)
        self.assertEqual(h.ask("मेरा नाम गणेश है", "hi", None, "", scope="s1:lessons")["id"], "my_name")
        self.assertIn("गणेश", h.ask("bye didi", "hi", None, "", scope="s1:lessons")["text"]["hi"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_same_in_browser(self):
        lines = list(NAME_LINES)
        c, _ = chat()
        talk = ["Hi, my name is Ganesh.", "class 6", "cricket", "bye didi"]
        py = {"names": [c.find_name(t) for t in lines], "talk": [[rid(r), r and r["text"]["hi"]] for r in (c.reply(t, "", "g") for t in talk)]}
        js = subprocess.run(
            ["node", "-e", "const C=require(process.argv[1]);const d=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8').split('{didi_en}').join(process.argv[process.argv.length-2]).split('{didi_hi}').join(process.argv[process.argv.length-1]));const c=C.build(d,()=>0);"
             "const a=JSON.parse(process.argv[3]),b=JSON.parse(process.argv[4]);"
             "console.log(JSON.stringify({names:a.map(t=>C.findName(c,t)),talk:b.map(t=>{const r=C.reply(c,t,'','g');return [r&&r.id,r&&r.text.hi];})}));",
             str(ROOT / "ui" / "js" / "chat.js"), str(CONTENT / "chat.json"), json.dumps(lines), json.dumps(talk), brand.EN, brand.HI],
            capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(js.returncode, 0, js.stderr)
        self.assertEqual(json.loads(js.stdout), py)


class NamesInTheHindiVoice(unittest.TestCase):
    def test_names_are_written_in_devanagari_after_known_words(self):
        from pragya.translit import name_to_devanagari
        from pragya.tts import speakable_hindi
        for en, hi in {"Aman": "अमन", "Riya": "रिया", "Priya": "प्रिया", "Pooja": "पूजा", "Anjali": "अंजली",
                       "Arjun": "अर्जुन", "Rohit": "रोहित", "Pinky": "पिंकी", "Sanjay": "संजय", "Neha": "नेहा"}.items():
            self.assertEqual(name_to_devanagari(en), hi, en)
        self.assertEqual(speakable_hindi("शाबाश, Aman! अब Notepad खोलो।"), "शाबाश, अमन! अब नोटपैड खोलो।")
        self.assertNotRegex(speakable_hindi("नमस्ते, Riya! Computer Didi यहाँ है।"), "[A-Za-z]")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_same_rules_in_the_app_voice(self):
        from pragya.translit import name_to_devanagari
        names = ["Aman", "Riya", "Sunny", "Imran", "Mohammed", "Champa", "Krishna", "Shreya", "Lakshmi", "Harpreet",
                 "Ayesha", "Kiran", "Fatima", "John", "Annu", "Deepak", "Bhavna", "Chhaya", "Gyan", "Xavier"]
        src = (ROOT / "ui" / "js" / "voice.js").read_text(encoding="utf-8")
        start = src.index("  const T_CONS")
        end = src.index("  /** Same as speakable_hindi()")
        js = subprocess.run(["node", "-e", src[start:end] + ";console.log(JSON.stringify(JSON.parse(process.argv[1]).map(nameToDevanagari)))",
                             json.dumps(names)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(js.returncode, 0, js.stderr)
        self.assertEqual(json.loads(js.stdout), [name_to_devanagari(n) for n in names])


if __name__ == "__main__":
    unittest.main()
