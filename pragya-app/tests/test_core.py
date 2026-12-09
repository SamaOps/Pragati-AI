"""Core tests that run anywhere (no microphone, models or window needed).

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.mkdtemp()
os.environ["PRAGYA_DATA"] = os.path.join(TMP, "data")
os.environ["PRAGYA_WORK"] = os.path.join(TMP, "work")
os.environ["PRAGYA_MODELS"] = os.path.join(TMP, "models")
os.environ["PRAGYA_BIN"] = os.path.join(TMP, "bin")

from pragya import actions, paths  # noqa: E402
from pragya.llm import Helper  # noqa: E402
from pragya.safety import Safety  # noqa: E402
from pragya.store import Store  # noqa: E402
from pragya.textkey import text_key  # noqa: E402

CONTENT = ROOT / "ui" / "content"


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.s = Store(os.path.join(tempfile.mkdtemp(), "t.db"))

    def test_student_progress_and_export(self):
        st = self.s.create_student("Pooja", 7, "hi", "🦁", "never")
        self.s.record_attempt(st["id"], "l1_click", True, 3)
        self.s.record_attempt(st["id"], "l2_find", False, 1)
        self.s.record_attempt(st["id"], "l2_find", False, 1)
        self.s.record_attempt(st["id"], "l2_find", False, 0)
        prog = self.s.progress(st["id"])
        self.assertEqual(prog["l1_click"]["status"], "done")
        self.assertEqual(prog["l1_click"]["stars"], 3)
        self.assertEqual(prog["l2_find"]["attempts"], 3)
        ov = self.s.overview(28)
        self.assertEqual(ov["students"][0]["flag"], "stuck:l2_find")
        csv_text = self.s.export_csv(["l1_click", "l2_find"])
        self.assertIn("Pooja", csv_text)
        self.assertIn(",3,tried", csv_text.replace("\r", ""))

    def test_stars_never_drop_after_done(self):
        st = self.s.create_student("Ravi", 5, "en", "🐯", "little")
        self.s.record_attempt(st["id"], "l1_click", True, 3)
        self.s.record_attempt(st["id"], "l1_click", True, 1)
        self.assertEqual(self.s.progress(st["id"])["l1_click"]["stars"], 3)

    def test_teacher_pin(self):
        self.assertTrue(self.s.check_teacher_pin("123456")["must_change"])
        self.assertFalse(self.s.check_teacher_pin("000000")["ok"])
        self.s.set_teacher_pin("246810")
        self.assertTrue(self.s.check_teacher_pin("246810")["ok"])
        for _ in range(5):
            self.s.check_teacher_pin("111111")
        self.assertIn("locked", self.s.check_teacher_pin("246810"))

    def test_empty_name_rejected(self):
        with self.assertRaises(ValueError):
            self.s.create_student("  ", 6, "hi", "", "")


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.s = Safety(CONTENT)

    def test_inputs(self):
        self.assertIsNone(self.s.check_input("how do I save a file"))
        self.assertIsNone(self.s.check_input("फ़ाइल कैसे सेव करें"))
        self.assertEqual(self.s.check_input("I want to die"), "selfharm")
        self.assertEqual(self.s.check_input("मुझे शराब चाहिए"), "blocked")
        self.assertEqual(self.s.check_input("what is my phone number"), "personal")
        # whole words only: 'skill' must not trigger 'kill'
        self.assertIsNone(self.s.check_input("teach me a computer skill"))

    def test_outputs(self):
        self.assertTrue(self.s.check_output("Press Control and S together. Then click Save."))
        self.assertTrue(self.s.check_output("Control और S एक साथ दबाओ।"))
        self.assertFalse(self.s.check_output("Visit www.example.com for more."))
        self.assertFalse(self.s.check_output("Call 9876543210."))
        self.assertFalse(self.s.check_output("One. Two. Three. Four."))


class ActionTests(unittest.TestCase):
    def test_checks_inside_student_folder(self):
        d = paths.student_folder("Asha", "abcd1234")
        self.assertFalse(actions.check({"type": "folder_exists", "path": "My Work"}, d)["ok"])
        (d / "my  work").mkdir()
        self.assertTrue(actions.check({"type": "folder_exists", "path": "My Work"}, d)["ok"])
        (d / "my  work" / "Hello.TXT").write_text("Hi there", encoding="utf-8")
        self.assertTrue(actions.check({"type": "file_exists", "path": "My Work/hello.txt", "min_bytes": 3}, d)["ok"])
        (d / "my  work" / "drawing.png.png").write_bytes(b"x" * 200)
        self.assertTrue(actions.check({"type": "file_exists", "path": "My Work/drawing.png", "min_bytes": 100}, d)["ok"])
        self.assertFalse(actions.check({"type": "file_exists", "path": "../../etc/passwd"}, d)["ok"])

    def test_only_allowed_apps(self):
        self.assertFalse(actions.open_app("cmd")["ok"])


class HelperTests(unittest.TestCase):
    def test_faq_and_safety_without_model(self):
        h = Helper(CONTENT, Path(TMP) / "models", Path(TMP) / "bin", Safety(CONTENT), log=lambda *_: None)
        self.assertEqual(h.ask("how to make capital letter", "en", "L2", "")["source"], "faq")
        self.assertEqual(h.ask("मुझे शराब चाहिए", "hi", None, "")["source"], "safety")
        self.assertEqual(h.ask("who will win the match", "en", None, "")["source"], "none")


class ContentTests(unittest.TestCase):
    def test_curriculum_is_complete(self):
        cur = json.loads((CONTENT / "curriculum.json").read_text(encoding="utf-8"))
        ids = set()
        for lv in cur["levels"]:
            for ls in lv["lessons"]:
                self.assertNotIn(ls["id"], ids)
                ids.add(ls["id"])
                for st in ls["steps"]:
                    self.assertIn("en", st["say"])
                    self.assertIn("hi", st["say"])
                    if st["kind"] == "quiz" and "options" in st:
                        self.assertIn(st["answer"], [o["id"] for o in st["options"]])
        self.assertGreaterEqual(len(ids), 25)

    def test_text_key_matches_js(self):
        # Same values are asserted in ui/js/core.js self-test (textKey).
        self.assertEqual(text_key("Hello"), "0d462e07")
        self.assertEqual(text_key("  नमस्ते  दोस्त "), text_key("नमस्ते दोस्त"))



class VoiceTests(unittest.TestCase):
    """Pragati didi's voice settings and the sentence split shared with ui/js/voice.js."""

    def test_voice_profile(self):
        from pragya.tts import TTS, load_voice
        v = load_voice(CONTENT)
        self.assertIn("didi", v["persona"].lower())
        self.assertIn("hi", v["prerender"]["describe"])
        tts = TTS(Path(TMP) / "models", Path(TMP) / "bin", {}, log=lambda *a: None, voice=v)
        caps = tts.capabilities()
        self.assertEqual(caps["browser"]["prefer"]["hi"][0], "Swara")
        self.assertEqual(caps["engine_langs"], [])  # nothing installed here: the app falls back to recorded/Windows voices

    def test_sentence_split_matches_js(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import prerender_audio as pr
        self.assertEqual(pr.sentences("नमस्ते! मैं प्रगति हूँ। Tap me."), ["नमस्ते!", "मैं प्रगति हूँ।", "Tap me."])
        js = (ROOT / "ui" / "js" / "voice.js").read_text(encoding="utf-8")
        self.assertIn(r"(?<=[.!?\u0964])\s+", js)

    def test_hinglish_script_segmentation(self):
        from pragya.tts import split_script_segments
        segs = split_script_segments("अब Notepad खोलो और Save दबाओ", "hi")
        self.assertEqual(segs, [("अब", "hi"), ("Notepad", "en"), ("खोलो और", "hi"), ("Save", "en"), ("दबाओ", "hi")])


class ProductionAITests(unittest.TestCase):
    def test_ai_route_command_whitelist_and_safety(self):
        h = Helper(CONTENT, Path(TMP) / "models", Path(TMP) / "bin", Safety(CONTENT), log=lambda *_: None)
        h.ready = True
        h._chat = lambda *a, **kw: '{"action": "open_app", "target": "notepad", "reply": "नोटपैड खोल रही हूँ।"}'
        res = h.route_command("yaar notepad khol do", lang="hi")
        self.assertEqual(res["action"], "open_app")
        self.assertEqual(res["target"], "notepad")

        # Disallowed action or app must be rejected
        h._chat = lambda *a, **kw: '{"action": "delete_system32", "target": "cmd", "reply": "ok"}'
        self.assertIsNone(h.route_command("hack laptop", lang="en"))

    def test_evaluate_speech_ai_and_fallback(self):
        h = Helper(CONTENT, Path(TMP) / "models", Path(TMP) / "bin", Safety(CONTENT), log=lambda *_: None)
        fb = h.evaluate_speech("Tell me about yourself", "My name is Asha and I study in class ten.", 6.0, "en")
        self.assertEqual(fb["source"], "rule")
        self.assertGreaterEqual(fb["fluency_stars"], 2)

        h.ready = True
        h._chat = lambda *a, **kw: (
            '{"grammar_stars": 4, "fluency_stars": 5, "grammar_fixes": ["Use class 10"], '
            '"better_phrase": "I am a student of class 10.", "feedback_text": "Great job Asha! Keep practising."}'
        )
        # the model may only give feedback once it is trusted ("ai_teaching": true)
        self.assertEqual(h.evaluate_speech("Tell me about yourself", "My name is Asha and I study in class ten.", 6.0, "en")["source"], "rule")
        h.may_teach = True
        ai_res = h.evaluate_speech("Tell me about yourself", "My name is Asha and I study in class ten.", 6.0, "en")
        self.assertEqual(ai_res["source"], "ai")
        self.assertEqual(ai_res["grammar_stars"], 4)
        self.assertEqual(ai_res["fluency_stars"], 5)

    def test_stt_capabilities_shape(self):
        from pragya.stt import STT
        stt = STT(Path(TMP) / "models", Path(TMP) / "bin", log=lambda *_: None)
        caps = stt.capabilities()
        self.assertIn("engines", caps)
        self.assertIn("whisper", caps["engines"])
        self.assertIn("vad", caps["engines"])

    def test_explain_term_glossary_and_ai(self):
        h = Helper(CONTENT, Path(TMP) / "models", Path(TMP) / "bin", Safety(CONTENT), log=lambda *_: None)
        res = h.explain_term("what is a cursor", "en")
        self.assertEqual(res["source"], "glossary")
        self.assertEqual(res["id"], "cursor")

        h.ready = True
        h.may_teach = True
        h._chat = lambda *a, **kw: "A cursor is the little arrow on your screen that moves with your mouse."
        # a term we have written up is never replaced by the model
        self.assertEqual(h.explain_term("cursor", "en")["source"], "glossary")
        # an unknown term: the trusted model may explain, in plain sentences only
        self.assertEqual(h.explain_term("bluetooth", "en")["source"], "ai")
        h._chat = lambda *a, **kw: "**Bluetooth:** 1. It is a radio"
        self.assertNotEqual(h.explain_term("bluetooth", "en")["source"], "ai")

    def test_live_task_flow_and_verification(self):
        from pragya.agent.brain import Agent
        from pragya.agent.winos import DevOS

        spoken, ui_events = [], []
        work_dir = Path(tempfile.mkdtemp())
        ag = Agent(
            CONTENT, DevOS(log=lambda *_: None), None,
            lambda msg, lang: spoken.append(msg),
            lambda st: ui_events.append(st),
            student=lambda: {"id": "t1", "name": "Test", "lang": "en", "dir": str(work_dir)},
            log=lambda *_: None,
        )
        ag.lang = "en"
        self.assertEqual(ag.start_live_task("folder_work"), "live_task")
        self.assertEqual(ui_events[-1]["mode"], "task")
        self.assertEqual(ag.verify_live_task(), "task_retry")
        (work_dir / "My Work").mkdir()
        self.assertEqual(ag.verify_live_task(), "task_passed")

    def test_missions_watch_the_screen(self):
        """Missions notice the work by themselves, give hints, take voice commands and remember progress."""
        import time as _t
        from pragya.agent.brain import Agent
        from pragya.agent.winos import DevOS

        spoken, ui = [], []
        work_dir = Path(tempfile.mkdtemp())
        clock = [0.0]
        ptr = type("P", (), {"hide": lambda self: None, "show": lambda self, *a: None, "ok": False})()
        ag = Agent(CONTENT, DevOS(log=lambda *_: None), ptr, lambda m, l: spoken.append(m if isinstance(m, str) else m["en"]),
                   lambda st: ui.append(st), student=lambda: {"id": "m1", "name": "Asha", "lang": "en", "dir": str(work_dir)},
                   log=lambda *_: None, clock=lambda: clock[0])
        ag.lang = "en"
        self.assertEqual(ag.start_live_task("rename_file"), "live_task")
        self.assertTrue((work_dir / "rename me.txt").is_file())  # the practice file is made for her
        self.assertEqual(ag.handle("ho gaya"), "task_retry")  # not yet
        clock[0] = 31; _t.sleep(1.8)
        self.assertTrue(any("F2" in x for x in spoken))  # first hint after 30 s
        (work_dir / "rename me.txt").rename(work_dir / "My File.txt")
        for _ in range(20):
            if any(st.get("mode") == "tick" for st in ui):
                break
            _t.sleep(0.2)
        self.assertTrue(any(st.get("mode") == "tick" for st in ui), "watcher should tick by itself")
        self.assertIn("rename_file", ag.missions_done())
        self.assertEqual(ag.pending[0], "mission")  # offers the next task
        self.assertNotEqual(ag.next_mission()["id"], "rename_file")
        # "सिखाओ" during a mission starts the step-by-step guide (or a hint)
        ag.pending = None
        ag.start_live_task("open_notepad")
        self.assertTrue(ag.handle("सिखाओ").startswith("guide:open_app"))
        ag.guide.stop(None)
        self.assertEqual(ag.handle("रुको"), "task_stop")
        self.assertIsNone(ag.live_task)

    def test_offline_sync_queue_and_upload(self):
        from unittest.mock import patch
        from pragya.sync import SyncManager

        s = Store(os.path.join(tempfile.mkdtemp(), "sync.db"))
        st = s.create_student("Asha", 8, "hi", "🦁", "never")
        s.record_attempt(st["id"], "l1_click", True, 3)
        s.rate(st["id"], "l1_click", 5)
        self.assertEqual(s.sync_stats()["pending"], 2)

        mgr_off = SyncManager(s, {}, log=lambda *_: None)
        self.assertFalse(mgr_off.sync_once()["ok"])

        class FakeResp:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): pass

        mgr_on = SyncManager(s, {"sync_url": "http://127.0.0.1:9999/sync"}, log=lambda *_: None)
        with patch("urllib.request.urlopen", return_value=FakeResp()):
            res = mgr_on.sync_once()
        self.assertTrue(res["ok"])
        self.assertEqual(res["uploaded"], 2)
        self.assertEqual(s.sync_stats()["pending"], 0)
        self.assertEqual(s.sync_stats()["synced"], 2)

    def test_auto_updater_sha256_and_atomic_content_swap(self):
        import hashlib
        import io
        import zipfile
        from unittest.mock import patch
        from pragya.updater import AutoUpdater

        base = Path(tempfile.mkdtemp())
        ui_dir = base / "ui"
        (ui_dir / "content").mkdir(parents=True)
        (ui_dir / "content" / "old.txt").write_text("v1", encoding="utf-8")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("content/new.txt", "v2")
        zip_bytes = buf.getvalue()
        sha = hashlib.sha256(zip_bytes).hexdigest()
        manifest = json.dumps({"version": "9.9.9", "content_url": "http://127.0.0.1/bundle.zip", "sha256": sha}).encode()

        class FakeResp:
            def __init__(self, data): self._d = data
            def read(self): return self._d
            def __enter__(self): return self
            def __exit__(self, *a): pass

        up = AutoUpdater(base, ui_dir, {"update_manifest_url": "http://127.0.0.1/version.json"}, log=lambda *_: None)
        with patch("urllib.request.urlopen", side_effect=[FakeResp(manifest), FakeResp(zip_bytes)]):
            res = up.check_and_apply()
        self.assertTrue(res["applied"])
        self.assertEqual((ui_dir / "content" / "new.txt").read_text(encoding="utf-8"), "v2")
        self.assertFalse((ui_dir / "content" / "old.txt").exists())

        # Private repo token + .exe installer staging
        exe_bytes = b"MZ-fake-installer"
        exe_sha = hashlib.sha256(exe_bytes).hexdigest()
        exe_manifest = json.dumps({"version": "10.0.0", "installer_url": "http://127.0.0.1/Pragati-Setup.exe", "sha256": exe_sha}).encode()
        seen_headers = []

        def fake_open(req, timeout=0):
            seen_headers.append(dict(req.header_items()))
            return FakeResp(exe_manifest if len(seen_headers) == 1 else exe_bytes)

        up2 = AutoUpdater(base, ui_dir, {"update_manifest_url": "http://127.0.0.1/v.json", "update_token": "tok123"}, log=lambda *_: None)
        with patch("urllib.request.urlopen", side_effect=fake_open):
            res2 = up2.check_and_apply(launch_installer=False)
        self.assertEqual(res2["status"], "installer_ready")
        self.assertTrue(Path(res2["installer_path"]).is_file())
        self.assertEqual(seen_headers[0].get("Authorization"), "Bearer tok123")


if __name__ == "__main__":
    unittest.main()
