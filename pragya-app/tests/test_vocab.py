"""Misheard tech words are spelled our way; everyday Hindi words are never changed; the AI cannot hang."""
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pragya import paths  # noqa: E402
from pragya.llm import Helper  # noqa: E402
from pragya.safety import Safety  # noqa: E402
from pragya.stt import whisper_garbage  # noqa: E402
from pragya.vocab import Vocab, _DEVA_WORD  # noqa: E402


class VocabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v = Vocab(paths.CONTENT_DIR)

    def test_misheard_words_seen_in_the_pilot_log(self):
        # what Whisper wrote on 10 Dec -> what the child said
        for heard, meant in [("वाईपाई", "वाई-फ़ाई"), ("वाई-पाइ", "वाई-फ़ाई"), ("पास्वर्त", "पासवर्ड"),
                             ("ब्राउडर", "ब्राउज़र"), ("नोटपैट", "नोटपैड"), ("पाइडन", "पाइथन")]:
            self.assertEqual(self.v.match(heard), meant, heard)

    def test_sentences_keep_their_punctuation(self):
        self.assertEqual(self.v.fix("वाई-पाइ क्या है? पास्वर्त भूल गया।"), ("वाई-फ़ाई क्या है? पासवर्ड भूल गया।", 2))
        self.assertEqual(self.v.fix("What is wifi?")[1], 1)
        self.assertEqual(self.v.fix("My bike got hit."), ("My bike got hit.", 0))

    def test_everyday_hindi_words_are_never_changed(self):
        words = set()
        for f in paths.CONTENT_DIR.glob("*.json"):
            words |= set(_DEVA_WORD.findall(f.read_text(encoding="utf-8")))
        self.assertGreater(len(words), 1000)
        changed = {w: self.v.match(w) for w in words if self.v.match(w) not in (None, w)}
        # only other spellings of our tech words may change
        allowed = {"कंप्यूटर", "डाउनलोड", "फ़ाइल", "फ़ोल्डर", "पाइथन", "ब्राउज़र", "लैपटॉप", "वाई-फ़ाई", "सेटिंग्स",
                   "वेबसाइट", "पीडीएफ"}
        self.assertTrue(set(changed.values()) <= allowed, changed)
        for w in ["पढ़ना", "बताना", "बनाना", "बिन", "मौसम", "बचाना", "पिता", "प्रोसेस", "कॉफ़ी", "बजाना"]:
            self.assertIn(self.v.match(w), (None, w), w)

    def test_repeated_word_is_not_heard(self):
        self.assertTrue(whisper_garbage("ब्राउडर, ब्राउडर, ब्राउडर, ब्राउडर, ब्राउडर, ब्राउडर"))


class SlowModel:
    """A stand-in for llama.cpp that writes one word every 0.2 s and never finishes a sentence."""

    def create_chat_completion(self, **kw):
        assert kw.get("stream")
        for _ in range(100):
            time.sleep(0.2)
            yield {"choices": [{"delta": {"content": "word "}}]}


class AiTimeLimitTests(unittest.TestCase):
    def test_slow_in_app_model_stops_at_the_limit(self):
        tmp = Path(tempfile.mkdtemp())
        h = Helper(paths.CONTENT_DIR, tmp / "models", tmp / "bin", Safety(paths.CONTENT_DIR), log=lambda *_: None)
        h._llama_cpp = SlowModel()
        t0 = time.monotonic()
        with self.assertRaises(TimeoutError):
            h._chat("What is wifi?", "", "English", timeout=1.0)
        self.assertLess(time.monotonic() - t0, 2.0)


if __name__ == "__main__":
    unittest.main()
