"""Her voice and the words on the screen go together, and the conversation starts soon (30 Dec 2026).

Causes found: the voice engine ran on one processor core, the text was shown seconds before the sound, Whisper read
30 seconds of sound for a two second answer (twice), and answers that took longer than 23 s were thrown away."""
import http.client
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from pragya.main import make_local_handler
from pragya.stt import STT
from pragya.voicecache import VoiceCache

UI = Path(__file__).resolve().parent.parent / "ui"
KEY = "ab" * 32
WAV = b"RIFF" + b"\0" * 996


def read(*p):
    return UI.joinpath(*p).read_text(encoding="utf-8")


class VoiceCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "voice-cache"

    def test_kept_over_a_restart(self):
        self.assertTrue(VoiceCache(self.dir).put(KEY, WAV))
        self.assertEqual(VoiceCache(self.dir).get(KEY), WAV)

    def test_only_sound_and_only_its_own_folder(self):
        c = VoiceCache(self.dir)
        self.assertFalse(c.put("../../x", WAV)); self.assertFalse(c.put(KEY, b"<html>"))
        self.assertIsNone(c.get("../pragya.db")); self.assertIsNone(c.get(KEY))

    def test_never_grows_past_its_limit(self):
        c = VoiceCache(self.dir, max_bytes=10_000)
        for i in range(40):
            c.put(f"{i:064x}", WAV)
        self.assertLessEqual(sum(f.stat().st_size for f in self.dir.iterdir()), 10_000)
        self.assertIsNotNone(c.get(f"{39:064x}"))


class PageServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        h = make_local_handler(UI, SimpleNamespace(), token="t", voice_cache=VoiceCache(Path(self.tmp.name) / "v"))
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), h)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close); self.addCleanup(self.srv.shutdown)

    def ask(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)
        try:
            c.request(method, path, body, headers or {}); r = c.getresponse(); return r, r.read()
        finally:
            c.close()

    def test_pages_and_engine_files_allow_several_cores(self):
        for path in ("/orb.html", "/index.html", "/swara-voice/voice-files/piper-wasm/piper_worker.js"):
            r, _ = self.ask("GET", path)
            self.assertEqual(r.status, 200)
            self.assertEqual(r.getheader("Cross-Origin-Opener-Policy"), "same-origin")
            self.assertEqual(r.getheader("Cross-Origin-Embedder-Policy"), "require-corp")

    def test_a_sentence_is_kept_and_given_back(self):
        url = "/voice-cache/" + KEY
        self.assertEqual(self.ask("GET", url)[0].status, 204)
        self.assertEqual(self.ask("POST", url)[0].status, 403)  # not without the page's token
        self.assertEqual(self.ask("POST", url, WAV, {"X-Pragati-Token": "t"})[0].status, 204)
        self.assertEqual(self.ask("GET", url)[1], WAV)


class ShortListeningTests(unittest.TestCase):
    def setUp(self):
        self.seen = []
        self.model = SimpleNamespace(encode=self.encode)
        self.log = []
        STT._short_window(SimpleNamespace(WINDOW_WORK_S=STT.WINDOW_WORK_S, log=self.log.append), self.model)

    def encode(self, f):
        self.seen.append(f.shape[-1]); return object()

    @staticmethod
    def sound(seconds, value=1.0):
        f = np.zeros((80, 3000), np.float32); f[:, : int(seconds * 100)] = value; return f

    def test_only_the_words_and_some_silence_are_read(self):
        self.model.encode(self.sound(3))
        self.assertLessEqual(self.seen[0], 1300); self.assertGreaterEqual(self.seen[0], 700); self.assertEqual(self.seen[0] % 2, 0)

    def test_the_second_language_uses_the_same_reading(self):
        a = self.model.encode(self.sound(3)); b = self.model.encode(self.sound(3))
        self.assertIs(a, b); self.assertEqual(len(self.seen), 1)
        self.model.encode(self.sound(3, 2.0)); self.assertEqual(len(self.seen), 2)  # other words: read again

    def test_long_speech_is_never_cut(self):
        self.model.encode(self.sound(29)); self.assertEqual(self.seen[-1], 3000)

    def test_an_engine_that_refuses_a_short_window_reads_all(self):
        def fussy(f):
            if f.shape[-1] != 3000: raise ValueError("shape")
            return "all"
        m = SimpleNamespace(encode=fussy)
        STT._short_window(SimpleNamespace(WINDOW_WORK_S=1.3, log=self.log.append), m)
        self.assertEqual(m.encode(self.sound(3)), "all"); self.assertEqual(m.encode(self.sound(3)), "all")


class StartOrderTests(unittest.TestCase):
    def test_her_first_words_come_before_the_big_model(self):
        order = []
        s = SimpleNamespace(log=order.append, _whisper_available=lambda: (order.append("whisper"), False)[1])
        s.__dict__.update({n: (lambda *a, **k: None) for n in ("_get_model", "_get_vad", "_load_vad", "_vosk_model", "_model")})
        try:
            STT.warm_up(s, langs=(), before_whisper=lambda: order.append("voice first"))
        except AttributeError as e:
            self.fail(f"warm_up needs {e}")
        self.assertLess(order.index("voice first"), order.index("whisper"))


class WordsFollowTheVoiceTests(unittest.TestCase):
    def test_words_are_hidden_until_they_are_said(self):
        for css, cap in (("orb.css", ".speaking .follow .w:not(.lit){opacity:0}"), ("app.css", ".cap.follow .w:not(.lit){opacity:0}")):
            self.assertIn(cap, read("css", css)); self.assertIn(".late .w:not(.lit){opacity:.4}", read("css", css))

    def test_the_chat_has_the_whole_message_and_the_caption_only_follows(self):
        orb, voice = read("js", "orb.js"), read("js", "voice.js")
        self.assertIn('addFeed("ai", t,', orb); self.assertIn("speak(t, S.lang, true)", orb)
        self.assertNotIn("mirror", orb + voice)  # the chat never waits for the voice
        self.assertRegex(voice, r"function endCaption\(\) \{\s+karaoke\(1\);\s+if \(liveLine")

    def test_the_helper_only_uses_parts_that_are_on_its_page(self):
        # $("#say") did not exist: her "Thinking" message broke every time it was sent
        ids = set(re.findall(r'\$\("#([A-Za-z]+)"\)', read("js", "orb.js"))) - {"typingMsg"}
        self.assertEqual(ids - set(re.findall(r'id="([A-Za-z]+)"', read("orb.html"))), set())

    def test_the_wrong_live_guess_does_not_stay(self):
        self.assertRegex(read("js", "orb.js"), r'r\.unsure\) \$\("#you"\)\.textContent = ""')
        self.assertRegex(read("js", "core.js"), r'if \(!r\.text\) \{\s+P\.\$\("#you"\)\.textContent = ""')

    def test_a_broken_hearing_frees_the_mic(self):
        from pragya.agent.service import OrbApi

        def boom(*a, **k): raise RuntimeError("mic gone")
        o = OrbApi.__new__(OrbApi); o._busy = False; o._win = None
        o._agent = SimpleNamespace(lang="hi"); o._commands = lambda lang: []
        o._main = SimpleNamespace(_stt=SimpleNamespace(listen=boom))
        o._listen_no = 0; o._listen_lock = threading.Lock()
        with self.assertRaises(RuntimeError): o.listen()
        self.assertFalse(o._busy)

    def helper(self, listen):
        from pragya.agent.service import OrbApi
        o = OrbApi.__new__(OrbApi); o._busy = False; o._listen_no = 0; o._listen_lock = threading.Lock()
        o.sent = []; o._js = o.sent.append; o._commands = lambda lang: []
        o._agent = SimpleNamespace(lang="hi", handle=lambda t: o.sent.append("answer " + t))
        o.stopped = threading.Event()
        o._main = SimpleNamespace(_stt=SimpleNamespace(listen=lambda *a, **k: listen(o), cancel=o.stopped.set))
        return o

    def test_the_childs_words_come_before_her_answer(self):
        o = self.helper(lambda o: {"ok": True, "text": "नमस्ते"})
        self.assertTrue(o.listen()["told"])
        for _ in range(100):
            if len(o.sent) > 1: break
            threading.Event().wait(0.02)
        self.assertTrue(o.sent[0].startswith("Orb.said(")); self.assertEqual(o.sent[1], "answer नमस्ते")

    def test_a_new_tap_wins_over_the_one_she_is_working_on(self):
        n, began = [], threading.Event()

        def listen(o):
            n.append(1)
            if len(n) == 1:
                began.set(); o.stopped.wait(5); return {"ok": True, "text": "पुराना"}
            return {"ok": True, "text": "नया"}
        o = self.helper(listen); first = {}
        t = threading.Thread(target=lambda: first.update(o.listen())); t.start(); began.wait(5)
        self.assertEqual(o.listen()["text"], "नया"); t.join(5)
        self.assertTrue(first["cancelled"]); self.assertFalse(any("पुराना" in s for s in o.sent))

    def test_slow_hearings_are_not_thrown_away(self):
        src = (UI.parent / "pragya" / "stt.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(int(re.search(r"fut\.result\(timeout=max_seconds \+ (\d+)\)", src).group(1)), 60)


if __name__ == "__main__":
    unittest.main()
