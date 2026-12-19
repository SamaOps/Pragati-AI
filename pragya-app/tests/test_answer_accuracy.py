"""What Didi must not let the AI guess (18 Dec: she heard "Ganesh." and the offline AI made up a wrong story about
Ganesh ji, which was then saved and would have been said again), and what voice recognition must not pass on."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pragya.ai_memory import AiMemory, too_short
from pragya.llm import Helper
from pragya.safety import Safety
from pragya.stt import mostly_hints, prompt_echo, whisper_phantom

CONTENT = Path(__file__).resolve().parents[1] / "ui" / "content"


class FakeResp:
    def __init__(self, data): self.data = data
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return json.dumps(self.data).encode()


class NotForTheAiTests(unittest.TestCase):
    def setUp(self):
        self.h = Helper(CONTENT, Path("/nonexistent"), Path("/nonexistent"), Safety(CONTENT), log=lambda m: None)
        self.h.configure_online("https://example.invalid/sync", "t")
        self.h.may_answer = True
        self.asked = []

        def fake_open(req, timeout=0):  # the AI: it would answer anything
            self.asked.append(json.loads(req.data.decode())["question"])
            return FakeResp({"ok": True, "text": "गणेश जी का मुख्य रूप शंकर के रूप में है।"})
        self.p = mock.patch("urllib.request.urlopen", fake_open)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_a_lone_word_gets_ask_a_full_question_not_an_ai_guess(self):
        r = self.h.ask("Ganesh.", "hi", None, "")
        self.assertEqual(r["source"], "chat")
        self.assertTrue(r.get("vague"))
        self.assertIn("Ganesh", r["text"]["hi"])
        self.assertIn("पूरा सवाल", r["text"]["hi"])
        self.assertEqual(self.asked, [])  # the AI was never asked
        self.assertTrue(r["alts"])  # and the child gets questions to tap

    def test_the_childs_own_name_is_a_hello(self):
        r = self.h.ask("Ganesh", "hi", None, "", name="Ganesh Kumar")
        self.assertIn("हाँ Ganesh Kumar", r["text"]["hi"])
        self.assertEqual(self.asked, [])

    def test_gods_religion_and_politics_go_to_elders_and_teacher(self):
        for q in ("गणेश जी कौन हैं?", "bhagwan kaun hai", "modi kaun hai", "who is lord shiva"):
            r = self.h.ask(q, "hi", None, "")
            self.assertEqual(r["source"], "chat", q)
            self.assertIn("बड़ों", r["text"]["hi"], q)
        self.assertEqual(self.asked, [])

    def test_ram_is_still_a_computer_word(self):
        self.assertFalse(self.h.safety.about_beliefs("RAM kya hai"))
        self.assertFalse(self.h.vague("RAM kya hai"))

    def test_a_real_question_still_reaches_the_ai(self):
        r = self.h.ask("how do bees make honey", "en", None, "")
        self.assertEqual(self.asked, ["how do bees make honey"])
        self.assertEqual(r["source"], "ai")


class SavedAnswerTests(unittest.TestCase):
    def test_one_word_answers_are_never_kept_or_reused(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "ai_answers.json"
            f.write_text(json.dumps([
                {"id": "a1", "q": "Ganesh.", "key": "ganesh", "lang": "hi", "a": "made up", "status": "new"},
                {"id": "a2", "q": "bluetooth kya hai", "key": "bluetooth", "lang": "hi", "a": "ok", "status": "new"},
            ], ensure_ascii=False), encoding="utf-8")
            m = AiMemory(f)
            self.assertIsNone(m.find("Ganesh.", "hi"))  # the old wrong answer is gone
            self.assertEqual(m.find("bluetooth kya hai", "hi")["a"], "ok")
            self.assertEqual(m.add("Ganesh", "again", "hi"), {})
            self.assertTrue(too_short("Ganesh."))
            self.assertFalse(too_short("bluetooth kya hai"))


class HeardRightTests(unittest.TestCase):
    def test_whisper_writing_back_its_hint_list_is_not_heard(self):
        # from the laptop's log, 16-18 Dec: the last two got past the older checks
        for t, c in (("ब्राउज़र, वाई-फ़ाई, माउस।", 0.19), ("ब्राउज़र, वाईटर, माउस।", 0.21), ("ब्राउज़र, वाईटरनेट, माउस।", 0.2)):
            self.assertTrue(prompt_echo(t, c), t)
        for t in ("ब्राउज़र क्या है?", "माउस।", "नोटपैड खोलो", "wifi kya hai", "computer and mouse", "पासवर्ड क्यों ज़रूरी है"):
            self.assertFalse(mostly_hints(t), t)
            self.assertFalse(prompt_echo(t, 0.6), t)

    def test_stock_phrases_from_short_unsure_clips_are_dropped(self):
        self.assertTrue(whisper_phantom("Good morning, everybody.", 1.5, 0.55))
        self.assertTrue(whisper_phantom("Thanks for watching!", 2.0, 0.4))
        self.assertFalse(whisper_phantom("Thank you.", 1.2, 0.9))  # said clearly: kept
        self.assertFalse(whisper_phantom("Ganesh.", 1.7, 0.8))


if __name__ == "__main__":
    unittest.main()


class VeryUnsureSpeechTests(unittest.TestCase):
    def test_two_hint_words_from_a_quiet_room_are_dropped(self):
        from pragya.stt import prompt_echo
        self.assertTrue(prompt_echo("ब्राउज़र, माउस।", 0.24))
        self.assertFalse(prompt_echo("वाईफाई पासवर्ड", 0.6))  # a clear two-word question stays

    def test_floating_didi_asks_again_when_very_unsure_even_with_a_known_word(self):
        from types import SimpleNamespace
        from pragya.agent.service import OrbApi
        svc = OrbApi.__new__(OrbApi)
        svc._main = SimpleNamespace(_stt=SimpleNamespace(vocab=SimpleNamespace(fix=lambda t: (t, 1))))
        self.assertTrue(svc._unsure({"engine": "whisper", "conf": 0.24, "text": "विश्वर्डर, माउस।"}))
        self.assertFalse(svc._unsure({"engine": "whisper", "conf": 0.42, "text": "माउस क्या है"}))
        self.assertFalse(svc._unsure({"engine": "whisper", "conf": 0.8, "text": "hello"}))
