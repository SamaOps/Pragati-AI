"""Didi learns: unanswered questions go to the team (without names), approved answers come back and win."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pragya.answers import ApprovedAnswers, question_event, question_key, scrub
from pragya.llm import Helper
from pragya.safety import Safety
from pragya.store import open_store
from pragya.sync import SyncManager

CONTENT = Path(__file__).resolve().parents[1] / "ui" / "content"


class FakeResp:
    def __init__(self, data): self.data = data
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return json.dumps(self.data).encode()


def bank(tmp):
    a = ApprovedAnswers(Path(tmp) / "approved_answers.json")
    a.save({"version": "1-1", "items": [
        {"id": 7, "key": question_key("दिल्ली में कितने जिले हैं"),
         "q": ["दिल्ली में कितने जिले हैं", "delhi me kitne jile hai"],
         "a": {"hi": "दिल्ली में 11 जिले हैं।", "en": "Delhi has 11 districts."}},
    ]})
    return a


class ApprovedMatchTest(unittest.TestCase):
    def test_same_question_other_spelling_and_filler(self):
        with tempfile.TemporaryDirectory() as t:
            a = bank(t)
            self.assertIsNotNone(a.match("दिल्ली में कितने ज़िले होते हैं"))   # nukta, other verb
            self.assertIsNotNone(a.match("Delhi mein kitne jile hain"))
            self.assertIsNone(a.match("मुंबई में कितने जिले हैं"))            # other city: not the same question
            self.assertIsNone(a.match("जिले"))

    def test_saved_copy_survives_restart(self):
        with tempfile.TemporaryDirectory() as t:
            bank(t)
            again = ApprovedAnswers(Path(t) / "approved_answers.json")
            self.assertEqual(again.version, "1-1")
            self.assertIsNotNone(again.match("delhi me kitne jile hai"))


class PrivacyTest(unittest.TestCase):
    def test_name_and_numbers_removed(self):
        self.assertEqual(scrub("Soham ka phone 98765 43210 kya hai", "Soham Kumar"), "ka phone kya hai")
        self.assertNotIn("@", scrub("mera email ram@x.com hai"))

    def test_no_event_for_noise(self):
        self.assertIsNone(question_event("haan", "hi", "none"))
        ev = question_event("Priya bluetooth kya hota hai", "hi", "ai", "Bluetooth bina taar ke jodta hai.", 6, "Priya")
        self.assertNotIn("Priya", json.dumps(ev))
        self.assertNotIn("student_id", ev)
        self.assertEqual(ev["cls"], 6)


class HelperOrderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.h = Helper(CONTENT, Path("/nonexistent"), Path("/nonexistent"), Safety(CONTENT), log=lambda m: None)
        self.h.approved = bank(self.tmp.name)
        self.reported = []
        self.h.on_question = lambda q, lang, res, scope, name: self.reported.append((q, res["source"]))

    def tearDown(self):
        self.tmp.cleanup()

    def test_approved_answer_is_instant_and_not_reported(self):
        r = self.h.ask("delhi me kitne jile hai", "hi", None, "")
        self.assertEqual(r["source"], "approved")
        self.assertEqual(r["text"]["hi"], "दिल्ली में 11 जिले हैं।")
        self.assertEqual(self.reported, [])

    def test_unknown_question_is_reported(self):
        r = self.h.ask("dinosaur ke daant kitne the", "hi", None, "")
        self.assertEqual(r["source"], "none")
        self.assertEqual(self.reported[0][1], "none")

    def test_answer_bank_still_wins(self):
        r = self.h.ask("what is a mouse", "en", None, "")
        self.assertEqual(r["source"], "faq")


class SyncDownloadTest(unittest.TestCase):
    def test_download_and_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            store = open_store(str(Path(t) / "db.sqlite"))
            a = ApprovedAnswers(Path(t) / "approved_answers.json")
            sm = SyncManager(store, {"sync_url": "https://example.invalid/sync", "sync_token": "tok"}, log=lambda m: None, answers=a)
            seen = []

            def fake_open(req, timeout=0):
                seen.append((req.full_url, req.get_header("Authorization")))
                if "since=2-5" in req.full_url:
                    return FakeResp({"unchanged": True, "version": "2-5"})
                return FakeResp({"version": "2-5", "items": [{"id": 1, "key": "wifi", "q": ["wifi kya hai"], "a": {"hi": "वाई-फ़ाई…", "en": "Wi-Fi…"}}]})
            with mock.patch("urllib.request.urlopen", fake_open):
                self.assertTrue(sm.fetch_answers(force=True)["changed"])
                self.assertFalse(sm.fetch_answers(force=True)["changed"])
            self.assertTrue(seen[0][0].startswith("https://example.invalid/answers?"))
            self.assertEqual(seen[0][1], "Bearer tok")
            self.assertIsNotNone(a.match("wifi kya hai"))
            store.close()

    def test_offline_keeps_saved_copy(self):
        with tempfile.TemporaryDirectory() as t:
            store = open_store(str(Path(t) / "db.sqlite"))
            a = bank(t)
            sm = SyncManager(store, {"sync_url": "https://example.invalid/sync"}, log=lambda m: None, answers=a)
            with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
                self.assertFalse(sm.fetch_answers(force=True)["ok"])
            self.assertIsNotNone(a.match("delhi me kitne jile hai"))
            store.close()


if __name__ == "__main__":
    unittest.main()
