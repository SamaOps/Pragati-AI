import json
import unittest
from pathlib import Path
from unittest import mock

from pragya.llm import Helper
from pragya.safety import Safety

CONTENT = Path(__file__).resolve().parents[1] / "ui" / "content"


class FakeResp:
    def __init__(self, data): self.data = data
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return json.dumps(self.data).encode()


class AskMemoryTest(unittest.TestCase):
    def setUp(self):
        self.h = Helper(CONTENT, Path("/nonexistent"), Path("/nonexistent"), Safety(CONTENT), log=lambda m: None)
        self.h.configure_online("https://example.invalid/sync", "t"); self.h.may_answer = True
        self.sent = []

        def fake_open(req, timeout=0):
            self.sent.append(json.loads(req.data.decode()))
            return FakeResp({"ok": True, "text": "RAM ek chhoti yaad hai. Jaise copy par likhna."})
        self.p = mock.patch("urllib.request.urlopen", fake_open); self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_follow_up_carries_history_and_class_not_name(self):
        self.h._remember("RAM kya hai?", "RAM computer ki kaam karne wali yaad hai.", "s1:lessons")
        self.h._cls["s1:lessons"] = 6
        self.assertTrue(self.h.open_answer("example do", "hi", "s1:lessons"))
        body = self.sent[-1]
        self.assertEqual(body["level"], 6)
        self.assertEqual(body["history"][0]["content"], "RAM kya hai?")
        self.assertNotIn("name", body)

    def test_explain_again_works_online_without_local_ai(self):
        out = self.h.explain("RAM computer ki yaad hai.", "hi", "simpler", "RAM")
        self.assertTrue(out["ok"])
        self.assertEqual(self.sent[-1]["history"][-1]["content"], "RAM computer ki yaad hai.")

    def test_follow_up_detection(self):
        self.assertTrue(self.h._is_follow_up("example do"))
        self.assertTrue(self.h._is_follow_up("और बताओ"))
        self.assertFalse(self.h._is_follow_up("capital of India kya hai"))


if __name__ == "__main__":
    unittest.main()
