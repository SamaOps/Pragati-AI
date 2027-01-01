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
            self.assertTrue(lv.get("icon"), f"{lv['id']} missing icon")
            for ls in lv["lessons"]:
                self.assertTrue(ls.get("icon"), f"{ls['id']} missing icon")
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
        for _ in range(20):  # the offer comes a moment after the tick, on the watcher's thread
            if ag.pending:
                break
            _t.sleep(0.1)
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
        self.assertEqual(s.sync_stats()["pending"], 2)  # profile + attempt; ratings are not uploaded

        mgr_off = SyncManager(s, {}, log=lambda *_: None)
        self.assertFalse(mgr_off.sync_once()["ok"])

        s.set_setting("school_setup_done", "1")
        s.set_setting("school_udise", "1001")
        s.set_setting("school_name", "Pilot School")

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
            status = 200
            def __init__(self, data): self._d = io.BytesIO(data)
            def read(self, n=-1): return self._d.read(n)
            def __enter__(self): return self
            def __exit__(self, *a): pass

        up = AutoUpdater(base, ui_dir, {"update_manifest_url": "http://127.0.0.1/version.json"}, log=lambda *_: None)
        with patch("pragya.updater._OPENER.open", side_effect=[FakeResp(manifest), FakeResp(zip_bytes)]):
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
        with patch("pragya.updater._OPENER.open", side_effect=fake_open):
            res2 = up2.check_and_apply(launch_installer=False)
        self.assertEqual(res2["status"], "installer_ready")
        self.assertTrue(Path(res2["installer_path"]).is_file())
        self.assertEqual(seen_headers[0].get("Authorization"), "Bearer tok123")

        # Second check with same version & matching cached SHA-256 skips re-downloading
        call_count = 0
        def fake_manifest_only(req, timeout=5):
            nonlocal call_count
            call_count += 1
            if call_count > 1:
                raise AssertionError("should not re-download cached installer")
            return FakeResp(exe_manifest)

        with patch("pragya.updater._OPENER.open", side_effect=fake_manifest_only):
            res3 = up2.check_and_apply(launch_installer=False)
        self.assertEqual(res3["status"], "installer_ready")
        self.assertEqual(call_count, 1)

        # launch_staged spawns detached silent installer on Windows
        with patch("pragya.updater.os.name", "nt"), patch("pragya.updater.subprocess.Popen") as popen:
            self.assertTrue(up2.launch_staged(delay_s=2.0))
            popen.assert_called_once()
            self.assertEqual(up2.state["status"], "installer_launched")


@unittest.skipUnless(os.name == "nt", "Windows only")
class UpdateLaunchOnWindowsTests(unittest.TestCase):
    """Really start a stand-in installer, the way Pragati does when it closes (a faked Popen hid broken quotes)."""

    def test_installer_runs_after_the_wait(self):
        import time
        from pragya.updater import AutoUpdater

        for folder in ("plain", "with space & sign"):
            with self.subTest(folder=folder), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                d = Path(tmp) / folder
                d.mkdir()
                setup, ran = d / "Pragati-Setup-9.9.9.bat", d / "ran.txt"
                setup.write_text('@echo %* > "%~dp0ran.txt"\n', encoding="ascii")
                up = AutoUpdater(d, d, {}, log=lambda m: None)
                up.state.update(status="installer_ready", installer_path=str(setup))
                self.assertTrue(up.launch_staged(delay_s=1.0))
                end = time.time() + 20
                while time.time() < end and not (ran.is_file() and ran.stat().st_size):
                    time.sleep(0.1)
                self.assertTrue(ran.is_file(), "the installer was never started")
                self.assertIn("/VERYSILENT", ran.read_text())


class AutoUpdaterReliabilityTests(unittest.TestCase):
    """School wifi drops, laptops are switched off instead of closed, tokens expire."""

    class Resp:
        def __init__(self, data, status=200):
            import io
            self._d, self.status = io.BytesIO(data), status
        def read(self, n=-1): return self._d.read(n)
        def __enter__(self): return self
        def __exit__(self, *a): pass

    def _manifest(self, data, version="10.0.0"):
        import hashlib
        return json.dumps({"version": version, "installer_url": "http://127.0.0.1/Pragati-Setup.exe",
                           "sha256": hashlib.sha256(data).hexdigest()}).encode()

    def test_broken_download_continues_where_it_stopped(self):
        from unittest.mock import patch
        from pragya.updater import AutoUpdater

        base = Path(tempfile.mkdtemp())
        exe = b"MZ" + bytes(range(256)) * 9000          # ~2.3 MB, more than one chunk
        logs, ranges = [], []

        def first(req, timeout=0):
            if "v.json" in req.full_url:
                return self.Resp(self._manifest(exe))
            class Cut(self.Resp):                           # the wifi drops after 1.5 MB
                def read(s, n=-1):
                    if s._d.tell() >= 1_500_000:
                        raise ConnectionResetError("wifi dropped")
                    return s._d.read(min(n, 1_500_000 - s._d.tell()))
            return Cut(exe)

        up = AutoUpdater(base, base / "ui", {"update_manifest_url": "http://127.0.0.1/v.json"}, log=logs.append)
        with patch("pragya.updater._OPENER.open", side_effect=first):
            self.assertEqual(up.check_and_apply()["status"], "offline_or_error")
        self.assertTrue(any("wifi dropped" in l for l in logs))          # the reason is in the log
        part = base / "updates" / "Pragati-Setup-10.0.0.exe.part"
        self.assertEqual(part.stat().st_size, 1_500_000)

        def second(req, timeout=0):
            if "v.json" in req.full_url:
                return self.Resp(self._manifest(exe))
            ranges.append(req.get_header("Range"))
            return self.Resp(exe[1_500_000:], status=206)
        with patch("pragya.updater._OPENER.open", side_effect=second):
            res = up.check_and_apply()
        self.assertEqual(res["status"], "installer_ready")
        self.assertEqual(ranges, ["bytes=1500000-"])
        self.assertEqual(Path(res["installer_path"]).read_bytes(), exe)
        self.assertFalse(part.exists())

    def test_bad_saved_part_heals_in_the_same_run(self):
        """A .part an older Pragati wrote badly (13 Dec, 0.1.10): one clean download at once, not a failed run."""
        from unittest.mock import patch
        from pragya.updater import AutoUpdater

        base = Path(tempfile.mkdtemp())
        exe = b"MZ" + bytes(range(256)) * 9000
        upd = base / "updates"; upd.mkdir()
        (upd / "Pragati-Setup-10.0.0.exe.part").write_bytes(b"X" * 1_500_000)  # wrong bytes
        ranges = []

        def serve(req, timeout=0):
            if "v.json" in req.full_url:
                return self.Resp(self._manifest(exe))
            ranges.append(req.get_header("Range"))
            return self.Resp(exe[1_500_000:], status=206) if req.get_header("Range") else self.Resp(exe)
        up = AutoUpdater(base, base / "ui", {"update_manifest_url": "http://127.0.0.1/v.json"}, log=lambda *_: None)
        with patch("pragya.updater._OPENER.open", side_effect=serve):
            res = up.check_and_apply()
        self.assertEqual(res["status"], "installer_ready")
        self.assertEqual(ranges, ["bytes=1500000-", None])  # tried to continue, then once from the start
        self.assertEqual(Path(res["installer_path"]).read_bytes(), exe)

    def test_expired_token_falls_back_to_public_download(self):
        import urllib.error
        from unittest.mock import patch
        from pragya.updater import AutoUpdater

        base = Path(tempfile.mkdtemp())
        rel = json.dumps({"tag_name": "v0.0.1", "assets": []}).encode()
        seen = []

        def fake(req, timeout=0):
            seen.append(req.get_header("Authorization"))
            if req.get_header("Authorization"):
                raise urllib.error.HTTPError(req.full_url, 401, "Bad credentials", {}, None)
            return self.Resp(rel)
        up = AutoUpdater(base, base / "ui", {"update_github_repo": "o/r", "update_token": "old"}, log=lambda *_: None)
        with patch("pragya.updater._OPENER.open", side_effect=fake):
            self.assertEqual(up.check_and_apply()["status"], "up_to_date")
        self.assertEqual(seen, ["Bearer old", None])

    def test_downloaded_update_installs_at_next_start(self):
        import hashlib
        from pragya import updater

        base = Path(tempfile.mkdtemp())
        upd = base / "updates"
        upd.mkdir()
        new, old = upd / "Pragati-Setup-99.0.0.exe", upd / "Pragati-Setup-0.0.1.exe"
        new.write_bytes(b"MZ-new")
        (upd / "Pragati-Setup-99.0.0.exe.sha256").write_text(hashlib.sha256(b"MZ-new").hexdigest())
        old.write_bytes(b"MZ-old")
        (upd / "Pragati-Setup-0.0.2.exe.part").write_bytes(b"half")
        ran = []
        self.assertTrue(updater.install_staged_at_start(base, log=lambda *_: None, launch=ran.append))
        self.assertEqual(ran[0][0], str(new))
        self.assertIn("/STARTAPP", ran[0])
        self.assertFalse(old.exists())                                   # older installers are cleaned up
        self.assertFalse((upd / "Pragati-Setup-0.0.2.exe.part").exists())

        new.write_bytes(b"MZ-corrupted")                                 # damaged on disk: not run, deleted
        self.assertFalse(updater.install_staged_at_start(base, log=lambda *_: None, launch=ran.append))
        self.assertFalse(new.exists())
        self.assertEqual(len(ran), 1)

    def test_an_update_that_keeps_failing_does_not_block_the_app(self):
        import hashlib
        from pragya import updater

        base = Path(tempfile.mkdtemp()); upd = base / "updates"; upd.mkdir()
        new = upd / "Pragati-Setup-99.0.0.exe"; new.write_bytes(b"MZ-new")
        (upd / "Pragati-Setup-99.0.0.exe.sha256").write_text(hashlib.sha256(b"MZ-new").hexdigest())
        ran = []
        for _ in range(updater.START_TRIES):  # the installer runs but Pragati stays old (blocked, cancelled)
            self.assertTrue(updater.install_staged_at_start(base, log=lambda *_: None, launch=ran.append))
        self.assertFalse(updater.install_staged_at_start(base, log=lambda *_: None, launch=ran.append))  # app opens
        self.assertTrue(new.exists())  # a good file is kept, not downloaded again
        self.assertFalse(updater.install_staged_at_start(base, log=lambda *_: None, launch=ran.append))  # and it waits some days
        self.assertEqual(len(ran), updater.START_TRIES)


class Phase1SecurityAndIsolationTests(unittest.TestCase):
    def test_teacher_session_gating(self):
        from pragya.api import Api

        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d) / "t.db")
            api = Api.__new__(Api)
            api._store = store
            api._lesson_ids = ["l1_click", "l2_find"]
            api._teacher_authed = False
            api._window = None

            self.assertEqual(api.teacher_overview().get("error"), "teacher login required")
            self.assertEqual(api.teacher_set_pin("654321").get("error"), "teacher login required")
            self.assertEqual(api.export_csv().get("error"), "teacher login required")

            self.assertFalse(api.teacher_login("000000")["ok"])
            self.assertEqual(api.teacher_overview().get("error"), "teacher login required")

            self.assertTrue(api.teacher_login("123456")["ok"])
            self.assertNotIn("error", api.teacher_overview())
            self.assertTrue(api.teacher_set_pin("654321")["ok"])
            from unittest.mock import patch
            with patch("pathlib.Path.home", return_value=Path(d)):
                self.assertIn("path", api.export_csv())

            self.assertTrue(api.teacher_logout()["ok"])
            self.assertEqual(api.teacher_overview().get("error"), "teacher login required")
            store.close()

    def test_llm_memory_isolated_by_scope(self):
        h = Helper(CONTENT, Path(TMP) / "models", Path(TMP) / "bin", Safety(CONTENT), log=lambda *_: None)
        h._remember("Q1", "A1", scope="s1:lessons")
        h._remember("Q2", "A2", scope="s2:lessons")
        h._remember("Q3", "A3", scope="s1:desktop")

        self.assertEqual(len(h._histories.get("s1:lessons", [])), 2)
        self.assertEqual(len(h._histories.get("s2:lessons", [])), 2)
        self.assertEqual(len(h._histories.get("s1:desktop", [])), 2)

        h.clear_history("s1:")
        self.assertNotIn("s1:lessons", h._histories)
        self.assertNotIn("s1:desktop", h._histories)
        self.assertEqual(len(h._histories.get("s2:lessons", [])), 2)

    def test_store_log_turn_and_summary(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d) / "turns.db")
            st = store.create_student("Asha", 10, "hi", "🦁", "never")
            sid = st["id"]
            sess_id = store.start_session(sid)
            store.end_session(sess_id)
            store.log_turn(
                sid=sid, screen="lessons", heard="folder kya hai",
                conf=0.9, source="faq", latency_ms=42,
            )
            store.log_turn(
                sid=sid, screen="desktop", heard="samajh nahi aaya",
                conf=0.8, command="explain_simpler", source="none",
                confused=True, latency_ms=15,
            )
            summary = store.turn_summary()
            self.assertEqual(summary["total"], 2)
            self.assertEqual(summary["confused"], 1)
            self.assertEqual(summary["by_source"].get("none"), 1)
            self.assertEqual(summary["by_source"].get("faq"), 1)
            pending = store.pending_sync()
            kinds = {ev["kind"]: ev["payload"] for ev in pending}
            self.assertNotIn("turn", kinds)                        # voice turns stay on the laptop
            self.assertEqual({r["heard"] for r in store._all("SELECT heard FROM turns")}, {""})  # words not kept
            self.assertIn("student_profile", kinds)
            self.assertNotIn("name", kinds["student_profile"])
            store.close()
            self.assertIn("session", kinds)
            self.assertIn("duration_s", kinds["session"])

    def test_local_handler_token_and_host_protection(self):
        import io
        from pragya.main import make_local_handler

        class FakeApi:
            def ping(self):
                return {"pong": True}

        def run_req(handler_cls, method: str, path: str, headers: dict[str, str], body: bytes = b""):
            h = handler_cls.func.__new__(handler_cls.func)
            h.directory = handler_cls.keywords["directory"]
            h.path = path
            h.headers = headers
            h.rfile = io.BytesIO(body)
            h.wfile = io.BytesIO()
            status_box = []
            h.send_response = lambda code, msg=None: status_box.append(code)
            h.send_error = lambda code, msg=None: status_box.append(code)
            h.send_header = lambda k, v: None
            h.end_headers = lambda: None
            if method == "GET":
                h.do_GET()
            else:
                h.do_POST()
            return status_box[0], h.wfile.getvalue().decode("utf-8", errors="ignore")

        with tempfile.TemporaryDirectory() as d:
            ui_dir = Path(d)
            (ui_dir / "index.html").write_text("<html><head></head><body>hi</body></html>", encoding="utf-8")
            token = "test-secret-token-123"
            handler_cls = make_local_handler(ui_dir, FakeApi(), token=token)

            # HTML injects token meta
            code, html = run_req(handler_cls, "GET", "/index.html", {"Host": "127.0.0.1:8000"})
            self.assertEqual(code, 200)
            self.assertIn(f'<meta name="pragya-token" content="{token}">', html)

            # Non-localhost Host -> 403
            code, _ = run_req(handler_cls, "GET", "/index.html", {"Host": "evil.example.com"})
            self.assertEqual(code, 403)

            # Missing token -> 403
            code, _ = run_req(
                handler_cls, "POST", "/api/ping",
                {"Host": "127.0.0.1:8000", "Content-Length": "2"}, b"[]",
            )
            self.assertEqual(code, 403)

            # Valid token -> 200
            code, raw = run_req(
                handler_cls, "POST", "/api/ping",
                {"Host": "127.0.0.1:8000", "X-Pragati-Token": token, "Content-Length": "2"}, b"[]",
            )
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(raw), {"pong": True})

            # SwaraVoice MIME types (critical on Windows where Registry may lack .wasm)
            self.assertEqual(handler_cls.func.extensions_map[".wasm"], "application/wasm")
            self.assertTrue(handler_cls.func.extensions_map[".js"].startswith("application/javascript"))

    def test_stale_answer_cancelled_when_new_question_arrives(self):
        from pragya.agent.brain import Agent

        ag = Agent.__new__(Agent)
        ag.lang = "en"
        ag.c = {"guides": []}
        ag.os = type("OS", (), {"last_user_window": lambda *_: {"title": ""}})()
        spoken = []
        ag.say = lambda msg, **kw: spoken.append(msg)
        ag._ui = lambda *a, **kw: None

        def fake_ask(q, lang, win, on_think=None, **kw):
            if q == "what is RAG":
                # Simulate a newer question arriving while RAG is still thinking
                ag._ask_seq += 1
                return {"text": "RAG answer", "source": "ai"}
            return {"text": "Python answer", "source": "ai"}

        ag.ask = fake_ask
        self.assertEqual(ag.answer("what is RAG"), "cancelled")
        self.assertEqual(spoken, [])
        self.assertEqual(ag.answer("what is python"), "answer:ai")
        self.assertEqual(spoken, ["Python answer"])

    def test_guide_done_during_live_task_restores_task_card(self):
        from pragya.agent.brain import Agent, Runner

        ag = Agent.__new__(Agent)
        ag.lang = "en"
        ag.store = None
        ag.pointer = type("P", (), {"hide": lambda *_: None})()
        ag.os = type("OS", (), {"real": False})()
        ag.c = {"missions": [{"id": "m1", "title": {"en": "Open Notepad"}, "goal": {"en": "Open it"}, "check": {"type": "app_open", "app": "notepad"}, "guide": "open_app"}]}
        ag.live_task = ag.c["missions"][0]
        ag.missions_done = lambda: []
        ag.student = lambda: None
        ag._practice_dir = lambda: Path(TMP)
        events = []
        ag._ui = lambda st: events.append(st)
        ag.say = lambda *a, **kw: None

        g = Runner.__new__(Runner)
        g.a = ag
        g.os = ag.os
        g.g = {"id": "open_app", "title": {"en": "Open"}, "steps": [{"say": {"en": "Click"}}]}
        g.i = 0
        g.active = True
        ag.guide = g
        # The task is not done yet (Notepad not open). Off Windows the real check always says "open".
        from unittest import mock
        with mock.patch("pragya.actions.check", return_value={"ok": False}):
            g.advance(silent=True)

        self.assertTrue(any(e.get("mode") == "task" for e in events))
        self.assertFalse(any(e.get("mode") == "done" for e in events))

    def test_tech_terms_answer_instantly_without_llm(self):
        h = Helper(CONTENT, Path(TMP) / "models", Path(TMP) / "bin", Safety(CONTENT), log=lambda *_: None)
        for q in ("what is python", "पाइडन क्या है", "what is RAG", "what is CPU"):
            res = h.ask(q, "hi", None, "")
            self.assertEqual(res["source"], "faq", q)
            self.assertTrue(res["id"].startswith("term:"), q)
            self.assertIn("simple", res)
            self.assertIn("example", res)


if __name__ == "__main__":
    unittest.main()
