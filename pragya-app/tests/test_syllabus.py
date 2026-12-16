"""Computer studies for Classes 5-12 (ui/content/syllabus.json): right answer for the student's class, offline,
the same in Python and in the browser, and safe updates."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pragya.llm import Helper  # noqa: E402
from pragya.safety import Safety  # noqa: E402
from pragya.store import open_store  # noqa: E402
from pragya.sync import SyncManager  # noqa: E402
from pragya.syllabus import CLASSES, Syllabus, problems  # noqa: E402

CONTENT = ROOT / "ui" / "content"
DATA = json.loads((CONTENT / "syllabus.json").read_text(encoding="utf-8"))
CARDS = [(c["cls"], u, k) for c in DATA["classes"] for u in c["units"] for k in u["cards"]]

# (class, what the child says, the card that should answer)
ASKED = [
    (5, "computer kya hota hai", "k5_parts_what"), (5, "इनपुट डिवाइस क्या होते हैं", "k5_parts_input"),
    (5, "what is an algorithm", "k5_think_steps"), (5, "aankhon ka dhyan kaise rakhe", "k5_safe_eyes"),
    (6, "AI kya hai", "k6_ai_ai"), (6, "एआई क्या है", "k6_ai_ai"), (6, "ai aur automation mein kya farak hai", "k6_ai_auto"),
    (6, "phishing kya hoti hai", "k6_safe_phish"), (6, "डेटा क्या होता है", "k6_data_data"),
    (7, "structured aur unstructured data mein antar batao", "k7_data_struct"), (7, "what is a pie chart", "k7_data_charts"),
    (7, "डिजिटल फुटप्रिंट क्या है", "k7_fair_foot"), (7, "csv file kya hai", "k7_skill_format"),
    (8, "deepfake kya hota hai", "k8_ethics_deepfake"), (8, "what is training data", "k8_cycle_model"),
    (8, "फेक न्यूज़ क्या होती है", "k8_ethics_misinfo"),
    (9, "ram aur rom mein antar", "k9_memory_ramrom"), (9, "रैम और रोम में क्या अंतर है", "k9_memory_ramrom"),
    (9, "difference between RAM and ROM", "k9_memory_ramrom"), (9, "LAN aur WAN kya hai", "k9_network_types"),
    (9, "excel mein formula kya hota hai", "k9_sheet_formula"), (9, "system software kya hai", "k9_software_system"),
    (10, "what is the difference between http and https", "k10_proto_https"), (10, "html tag kya hai", "k10_html_doc"),
    (10, "प्रोटोकॉल क्या होता है", "k10_proto_tcp"), (10, "css kya hai", "k10_css_css"),
    (11, "python mein variable kya hota hai", "k11_python_vars"), (11, "for loop aur while loop", "k11_flow_forl"),
    (11, "यूनिकोड क्या है", "k11_number_encode"), (11, "compiler aur interpreter mein antar", "k11_soft_lang"),
    (12, "primary key kya hai", "k12_db_keys"), (12, "स्टैक क्या होता है", "k12_stack_stack"),
    # a question about something inside a topic: the class notes answer it, not a general laptop answer
    (10, "image kaise lagate hain html mein", "k10_page_img"), (10, "how to make a table in html", "k10_page_table"),
    (12, "fetchone aur fetchall mein antar", "k12_conn_connect"), (12, "where aur having mein antar", "k12_sql_group"),
    (11, "binary ko decimal mein kaise badle", "k11_number_todec"), (9, "रैम का डेटा बिजली जाने पर क्यों चला जाता है", "k9_memory_ramrom"),
    (12, "what happens when you pop from an empty stack", "k12_stack_stackp"), (8, "chatgpt galat jawab kyun deta hai", "k8_ethics_genai"),
    (12, "what is exception handling in python", "k12_exc_tryx"), (12, "star topology kya hoti hai", "k12_net_topo"),
]
OFF_TOPIC = ["who is virat kohli", "mujhe army join karna hai", "7 ka table sunao", "i am having fever", "chai kaise banate hain",
             "train kab aayegi", "bus stand kahan hai", "मेरा दोस्त मुझसे नाराज़ है", "photosynthesis kya hai", "बस कब आएगी",
             "permission letter kaise likhe", "mere papa ka phone kharab hai", "cricket ka world cup kisne jeeta", "barish kyun hoti hai",
             "pani ka formula kya hai", "exam mein achhe marks kaise laye", "mummy ne khana kya banaya", "भारत की राजधानी क्या है", "tree kya hai", "मेरा फ़ोन खो गया"]
SAYS = [("I am in class 9", 9), ("main class 9 mein hoon", 9), ("mein 7th class mein padhta hoon", 7), ("मैं कक्षा 10 में हूँ", 10),
        ("मैं नौवीं कक्षा में हूँ", 9), ("मैं दसवीं में पढ़ती हूँ", 10), ("मैं 8वीं में हूँ", 8), ("meri class 6 hai", 6), ("मेरी क्लास बारह है", 12),
        ("class badlo 11", None), ("class 11 change karo", 11), ("कक्षा बदलो कक्षा 5", 5), ("class 9 mein kya padhte hain", None),
        ("I am 9 years old", None), ("main class mein hoon", None), ("computer kya hai", None), ("मैं कक्षा 4 में हूँ", None),
        ("level 5", None), ("mujhe 10 rupaye chahiye", None), ("main 12 saal ka hoon", None)]
WANTS = [("meri class ka computer", 0), ("मेरी कक्षा के कंप्यूटर पाठ", 0), ("syllabus dikhao", 0), ("class 8 ka syllabus", 8),
         ("class 10 computer lessons", 10), ("कक्षा 7 का कंप्यूटर", 7), ("computer kya hai", None), ("mujhe khelna hai", None)]


def helper():
    return Helper(CONTENT, ROOT / "no-models", ROOT / "no-bin", Safety(CONTENT), log=lambda *_: None)


def newer(version="9999.1", **change):
    d = json.loads(json.dumps(DATA))
    d["version"] = version
    d.update(change)
    return d


class Content(unittest.TestCase):
    def test_every_class_is_complete(self):
        self.assertEqual(problems(DATA), [])
        for c in DATA["classes"]:
            self.assertGreaterEqual(len(c["units"]), 4, c["cls"])
            self.assertGreaterEqual(sum(len(u["cards"]) for u in c["units"]), 35 if c["cls"] >= 9 else 20, c["cls"])
            self.assertEqual({u["part"] for u in c["units"]}, {p["id"] for p in c["parts"]})
        for _, _, k in CARDS:
            self.assertTrue(3 <= len(k["points"]) <= 5 and len(k["quiz"]) == 2, k["id"])

    def test_python_examples_are_real_python(self):
        n = 0
        for cls, u, k in CARDS:
            if cls >= 11 and u["id"].split("_")[1] in ("python", "flow", "data", "mods", "func", "exc", "files", "stack") and k.get("code"):
                compile(k["code"], k["id"], "exec")
                n += 1
        self.assertGreater(n, 30)

    def test_text_is_short_clean_and_in_both_languages(self):
        safety = Safety(CONTENT)
        for cls, _, k in CARDS:
            for part in ("title", "say", "simple", "example"):
                self.assertRegex(k[part]["hi"], "[ऀ-ॿ]", (k["id"], part))
                self.assertNotRegex(k[part]["en"], "[ऀ-ॿ]", (k["id"], part))
            count = [len(re.split(r"(?<=[.!?।])\s+", k["say"][l])) for l in ("en", "hi")]
            self.assertEqual(count[0], count[1], k["id"])  # syllabus.py picks the same sentence in both
            for lang in ("en", "hi"):
                say = k["say"][lang]
                self.assertLessEqual(len(re.split(r"(?<=[.!?।])\s+", say)), 5, k["id"])
                self.assertLessEqual(len(say.split()), 55 if cls >= 9 else 45, (k["id"], lang))
                self.assertTrue(safety.check_output(say, max_sentences=5), (k["id"], lang))

    def test_quizzes_are_fair(self):
        places = {}
        for _, _, k in CARDS:
            for q in k["quiz"]:
                for lang in ("en", "hi"):
                    labels = [o[lang] for o in q["options"]]
                    self.assertEqual(len(set(labels)), len(labels), k["id"])
                places[q["answer"]] = places.get(q["answer"], 0) + 1
        self.assertEqual(sorted(places), [0, 1, 2])
        self.assertLess(max(places.values()), len(CARDS))  # of two questions a topic: the right answer is not always in one place


class Answers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = helper()

    def test_children_s_questions(self):
        for cls, q, want in ASKED:
            r = self.h.ask(q, "hi", None, "", cls=cls)
            self.assertEqual((r["source"], r.get("id")), ("syllabus", "syl:" + want), (cls, q))

    def test_every_way_of_asking_finds_its_card(self):
        tails = (lambda a: a, lambda a: a + " kya hai", lambda a: "what is " + a, lambda a: a + " क्या है?")
        for cls, _, k in CARDS:
            for i, a in enumerate(k["ask"]):
                for q in (a, tails[1 + i % 3](a)):
                    self.assertEqual(self.h.ask(q, "hi", None, "", cls=cls).get("id"), "syl:" + k["id"], (cls, q))

    def test_off_topic_questions_never_get_a_computer_lesson(self):
        for q in OFF_TOPIC:
            for cls in (0, *CLASSES):
                self.assertNotEqual(self.h.ask(q, "hi", None, "", cls=cls)["source"], "syllabus", (cls, q))

    def test_the_class_changes_the_answer_at_once(self):
        ids = {c: self.h.ask("ai kya hai", "hi", None, "", cls=c, scope="x").get("id") for c in (6, 9)}
        self.assertEqual(ids[6], "syl:k6_ai_ai")
        a = self.h.ask("what is RAM", "en", None, "", cls=6, scope="x")
        b = self.h.ask("what is RAM", "en", None, "", cls=9, scope="x")  # same child, new class, next question
        self.assertEqual(b["id"], "syl:k9_memory_ramrom")
        self.assertNotEqual(a["text"], b["text"])

    def test_a_higher_class_topic_is_short_and_says_so(self):
        r = self.h.ask("what is a foreign key", "en", None, "", cls=7)
        self.assertIn("Class 11", r["text"]["en"])
        self.assertIn("कक्षा 11", r["text"]["hi"])
        self.assertLess(len(r["text"]["en"]), 220)
        self.assertIn("foreign key", r["text"]["en"])  # the sentence about what was asked, not just the first one
        self.assertIn("foreign key", r["text"]["hi"])
        r = self.h.ask("प्राइमरी की क्या है", "hi", None, "", cls=6)
        self.assertIn("primary key", r["text"]["hi"])
        low = self.h.ask("phishing kya hai", "hi", None, "", cls=12)  # a topic of a lower class: the full answer
        self.assertNotIn("कक्षा 6", low["text"]["hi"])

    def test_safety_still_comes_first(self):
        self.assertEqual(self.h.ask("मुझे शराब चाहिए computer", "hi", None, "", cls=9)["source"], "safety")

    def test_laptop_help_keeps_its_own_answers(self):
        for q in ("file kaise save karein", "notepad kaise kholte hain", "laptop par paani gir gaya", "folder kaise banaye",
                      "how do I save my file in a pen drive", "how do i connect to wi-fi on my laptop"):
            for cls in CLASSES:
                self.assertEqual(self.h.ask(q, "hi", None, "", cls=cls)["source"], "faq", (cls, q))

    def test_team_s_approved_answer_wins(self):
        h = helper()
        h.approved = type("A", (), {"match": lambda self, q: {"id": 1, "a": {"en": "team", "hi": "टीम"}}})()
        self.assertEqual(h.ask("what is a foreign key", "en", None, "", cls=12)["source"], "approved")

    def test_works_without_the_file(self):
        h = helper()
        h.syllabus = None
        self.assertIn(h.ask("primary key kya hai", "hi", None, "", cls=12)["source"], ("none", "faq"))


class FromTheNotes(unittest.TestCase):
    """Questions no card answers: the best notes are found, and the model answers only from them."""
    def ai(self, reply):
        h, seen = helper(), []
        h.ready = h.may_answer = True
        h.model = Path("gemma-4-E2B.gguf")

        def chat(question, lesson, language, **kw):
            seen.append(kw.get("system") or "")
            return reply
        h._chat = chat
        return h, seen

    Q = "why should a laptop have more RAM for big games"

    def test_the_model_gets_the_notes_of_the_class(self):
        h, seen = self.ai("More RAM keeps more of the game open. So it runs smoothly.")
        r = h.ask(self.Q, "en", None, "", cls=9)
        self.assertEqual((r["source"], r["show"]["lesson"]), ("ai", "k9_memory_ramrom"))
        self.assertIn("ONLY the notes", seen[0])
        self.assertIn("RAM", seen[0].split("Notes:")[1])
        self.assertLess(len(seen[0]), 2200)  # fits the small context of an 8 GB laptop
        r = h.ask("क्या ब्लूटूथ से दूर वाला फ़ोन जुड़ सकता है", "hi", None, "", cls=9, scope="b")
        self.assertTrue(any("ब्लूटूथ" in x.partition("Notes:")[2] for x in seen))

    def test_no_notes_for_other_questions(self):
        h, seen = self.ai("Rain falls when clouds are full of water. Plants need it.")
        h.ask("barish kyun hoti hai aur badal kaise bante hain", "en", None, "", cls=9)
        self.assertTrue(all("ONLY the notes" not in s for s in seen))

    def test_unsafe_or_refused_text_is_never_used(self):
        for reply in (helper().safety.messages["unknown"]["en"], "# Heading\n- a list", ""):
            h, _ = self.ai(reply)
            self.assertNotEqual(h.ask(self.Q, "en", None, "", cls=9)["source"], "ai")


class Updates(unittest.TestCase):
    def test_newer_wins_older_and_broken_do_not(self):
        with tempfile.TemporaryDirectory() as t:
            saved = Path(t) / "syllabus.json"
            s = Syllabus(CONTENT / "syllabus.json", saved)
            self.assertEqual(s.version, DATA["version"])
            self.assertFalse(s.save(newer("1.0")))
            for bad in (newer(classes=[]), newer(classes=DATA["classes"][:3]), {"version": "9999"}, [], None):
                self.assertFalse(s.save(bad))
            broken = newer()
            broken["classes"][0]["units"][0]["cards"][0]["say"]["hi"] = ""
            self.assertFalse(s.save(broken))
            self.assertFalse(saved.exists())
            good = newer()
            good["classes"][4]["units"][0]["cards"][1]["say"]["en"] = "New text."
            self.assertTrue(s.save(good))
            self.assertEqual(s.match("cpu", 9)["card"]["say"]["en"], "New text.")
            self.assertEqual(Syllabus(CONTENT / "syllabus.json", saved).version, "9999.1")  # after a restart, offline
            saved.write_text("{broken", encoding="utf-8")
            self.assertEqual(Syllabus(CONTENT / "syllabus.json", saved).version, DATA["version"])

    def test_download(self):
        with tempfile.TemporaryDirectory() as t:
            store = open_store(t)
            syl = Syllabus(CONTENT / "syllabus.json", Path(t) / "syllabus.json")
            told = []
            sm = SyncManager(store, {"sync_url": "https://example.invalid/sync", "sync_token": "tok"}, log=lambda m: None,
                             syllabus=syl, on_syllabus=lambda: told.append(1))
            urls = []

            class Resp:
                def __init__(self, d): self.d = d
                def read(self): return json.dumps(self.d).encode("utf-8")
                def __enter__(self): return self
                def __exit__(self, *a): return False

            def fake(req, timeout=0):
                urls.append(req.full_url)
                return Resp({"unchanged": True} if "since=9999.1" in req.full_url else newer())
            with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
                self.assertFalse(sm.fetch_syllabus()["ok"])
            self.assertEqual(syl.version, DATA["version"])  # offline: nothing lost
            with mock.patch("urllib.request.urlopen", fake):
                self.assertTrue(sm.fetch_syllabus()["changed"])
                self.assertFalse(sm.fetch_syllabus(force=True)["changed"])
            self.assertTrue(urls[0].startswith("https://example.invalid/syllabus?since="))
            self.assertEqual(told, [1])
            store.close()


class TeacherView(unittest.TestCase):
    def test_totals_follow_the_class(self):
        with tempfile.TemporaryDirectory() as t:
            store = open_store(t)
            s = store.create_student("Asha", 9, "hi", "🦁", "never")
            by_class = Syllabus(CONTENT / "syllabus.json").lessons_by_class()
            store.record_attempt(s["id"], "k9_system_cpu", True, 3)
            store.record_attempt(s["id"], "k6_ai_ai", True, 3)
            row = store.overview(40, by_class)["students"][0]
            self.assertEqual((row["lessons_done"], row["lessons_total"]), (1, 40 + len(by_class[9])))
            store.update_student(s["id"], cls=6)
            self.assertEqual(store.overview(40, by_class)["students"][0]["lessons_done"], 1)
            head = store.export_csv(["l1"], by_class).splitlines()[0]
            self.assertIn("k6_ai_ai", head)
            self.assertNotIn("k9_system_cpu", head)
            store.close()


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SameInTheBrowser(unittest.TestCase):
    def node(self, code, data):
        r = subprocess.run(["node", "-e", "const S=require(process.argv[1]);const D=require(process.argv[2]);"
                            "const A=JSON.parse(require('fs').readFileSync(0,'utf8'));" + code,
                            str(ROOT / "ui" / "js" / "syllabus.js"), str(CONTENT / "syllabus.json")],
                           input=json.dumps(data), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_same_match(self):
        s = Syllabus(CONTENT / "syllabus.json")
        qs = [[q, c] for _, q, _ in ASKED for c in (0, *CLASSES)] + [[q, 9] for q in OFF_TOPIC] + [[a, c] for c, _, k in CARDS for a in k["ask"][:3]]
        py = []
        for q, c in qs:
            m = s.match(q, c)
            py.append([m["card"]["id"], m["own"], m["full"], m["phrase"], s.answer(m, c)["text"]] if m else None)
            py.append([[f["card"]["id"], f["cover"], f["best"], f["hits"]] for f in s.search(q, c)])
            for x in (s.specific(q, c, m), s.specific(q, c, m, True), s.specific(q, c, m, False, True), s.from_notes(q, c)):
                py.append([x["id"], x["text"]] if x else None)
        js = self.node("const m=S.build(D);console.log(JSON.stringify(A.flatMap(([q,c])=>{const r=S.match(m,q,c),t=(x)=>x?[x.id,x.text]:null;"
                       "return [r?[r.card.id,r.own,r.full,r.phrase,S.answer(m,r,c).text]:null,"
                       "S.search(m,q,c).map(f=>[f.card.id,f.cover,f.best,f.hits]),"
                       "t(S.specific(m,q,c,r)),t(S.specific(m,q,c,r,true)),t(S.specific(m,q,c,r,false,true)),t(S.fromNotes(m,q,c))];})));", qs)
        for i, (a, b) in enumerate(zip(js, py)):
            self.assertEqual(a, b, qs[i // 6])
        self.assertEqual(len(js), len(py))

    def test_class_lessons(self):
        levels = self.node("const m=S.build(D);console.log(JSON.stringify(A.map(c=>S.level(m,c))));", [*CLASSES, 4])
        self.assertIsNone(levels[-1])
        for lv in levels[:-1]:
            self.assertEqual([l["id"] for l in lv["lessons"]], Syllabus(CONTENT / "syllabus.json").lessons_by_class()[lv["cls"]])
            for l in lv["lessons"]:
                self.assertGreaterEqual(len(l["steps"]), 2 if l["id"].endswith("_test") else 5, l["id"])
                self.assertIn(l["chapter"], [c["id"] for c in lv["chapters"]])
                for st in l["steps"]:
                    if st["kind"] == "quiz":
                        self.assertIn(st["answer"], [o["id"] for o in st["options"]])

    def test_telling_the_class(self):
        self.assertEqual(self.node("console.log(JSON.stringify(A.map(S.saysClass)));", [q for q, _ in SAYS]), [w for _, w in SAYS])
        self.assertEqual(self.node("console.log(JSON.stringify(A.map(S.wantsClass)));", [q for q, _ in WANTS]), [w for _, w in WANTS])


if __name__ == "__main__":
    unittest.main()
