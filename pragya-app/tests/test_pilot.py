"""Pilot-readiness: crash recovery, one copy at a time, speech detection, wake-word checks, Whisper size."""
from __future__ import annotations

import logging
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pragya import guard  # noqa: E402
from pragya.stt import STT, find_whisper_model  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class GuardTests(unittest.TestCase):
    def test_restarts_after_crash_and_stops_on_normal_exit(self):
        codes = iter([1, 1, 0])
        calls = []
        rc = guard.supervise(["--x"], logging.getLogger("t"), sleep=lambda s: None,
                             run=lambda cmd, env: calls.append(env[guard.CHILD_ENV]) or next(codes))
        self.assertEqual(rc, 0)
        self.assertEqual(len(calls), 3)

    def test_gives_up_after_too_many_crashes(self):
        calls = []
        rc = guard.supervise([], logging.getLogger("t"), sleep=lambda s: None,
                             run=lambda cmd, env: calls.append(1) or 3)
        self.assertEqual(rc, 3)
        self.assertEqual(len(calls), guard.MAX_RESTARTS + 1)

    def test_only_one_copy(self):
        with tempfile.TemporaryDirectory() as d:
            a = guard.SingleInstance(Path(d), "PragatiTest")
            b = guard.SingleInstance(Path(d), "PragatiTest")
            self.assertTrue(a.ok)
            self.assertFalse(b.ok)

    def test_log_rotates(self):
        with tempfile.TemporaryDirectory() as d:
            log = guard.setup_logging(Path(d))
            for _ in range(30000):
                log.info("x" * 100)
            logging.shutdown()
            files = sorted(p.name for p in Path(d).iterdir())
            self.assertLessEqual(len(files), 3)
            self.assertTrue(all((Path(d) / f).stat().st_size <= 2_100_000 for f in files))
            logging.getLogger().handlers[:] = []


class WhisperChoiceTests(unittest.TestCase):
    def _models(self, d, names):
        for n in names:
            (Path(d) / "stt" / n).mkdir(parents=True)
            (Path(d) / "stt" / n / "model.bin").write_bytes(b"x")

    def test_small_on_8gb_base_on_4gb(self):
        with tempfile.TemporaryDirectory() as d:
            self._models(d, ["whisper-base", "whisper-small"])
            self.assertEqual(find_whisper_model(Path(d), 8.0).name, "whisper-small")
            self.assertEqual(find_whisper_model(Path(d), 4.0).name, "whisper-base")
            self.assertEqual(find_whisper_model(Path(d), 4.0, "small").name, "whisper-small")

    def test_only_one_installed(self):
        with tempfile.TemporaryDirectory() as d:
            self._models(d, ["whisper-small"])
            self.assertEqual(find_whisper_model(Path(d), 4.0).name, "whisper-small")


@unittest.skipUnless((ROOT / "models" / "stt" / "silero_vad.onnx").is_file(), "Silero model not installed")
class SpeechDetectionTests(unittest.TestCase):
    def test_noise_is_not_speech_but_voice_is(self):
        import wave

        import numpy as np

        from pragya import vad

        v = vad.load(ROOT / "models")
        v.reset()
        noise = (np.random.default_rng(1).standard_normal(16000 * 2) * 3000).astype(np.int16)
        self.assertFalse(any(v.is_speech(noise[i:i + 4000].tobytes()) for i in range(0, len(noise), 4000)))
        clip = ROOT / "ui" / "voice-lab" / "kokoro-hf_beta-hi0.wav"
        if clip.is_file():
            w = wave.open(str(clip))
            a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            a = a[(np.arange(int(len(a) * 16000 / w.getframerate())) * w.getframerate() / 16000).astype(int)]
            v.reset()
            hits = sum(v.is_speech(a[i:i + 4000].tobytes()) for i in range(0, len(a), 4000))
            self.assertGreater(hits, len(a) // 4000 // 2)


class WakeCheckTests(unittest.TestCase):
    def setUp(self):
        self.stt = STT.__new__(STT)
        self.stt.log = lambda m: None
        self.stt._vad = None
        self.stt.model = lambda lang: None
        self.cfg = {"lang": "hi", "words": ["प्रगति", "pragati"]}

    def test_sure_name_wakes(self):
        res = {"text": "प्रगति", "result": [{"word": "प्रगति", "conf": 0.95}]}
        self.assertTrue(self.stt._wake_confirmed(res, self.cfg, []))

    def test_unsure_name_does_not_wake(self):
        res = {"text": "प्रगति", "result": [{"word": "प्रगति", "conf": 0.4}]}
        self.assertFalse(self.stt._wake_confirmed(res, self.cfg, []))

    def test_noise_without_speech_does_not_wake(self):
        class NoSpeech:
            pass

        self.stt._vad = NoSpeech()
        res = {"text": "प्रगति", "result": [{"word": "प्रगति", "conf": 0.99}]}
        self.assertFalse(self.stt._wake_confirmed(res, self.cfg, [(b"", False)] * 6))


if __name__ == "__main__":
    unittest.main()


class OpenAnswerTests(unittest.TestCase):
    """New questions ("what is Bluetooth?") get an AI answer, saved for next time and for the teacher."""

    def setUp(self):
        from pragya import paths
        from pragya.ai_memory import AiMemory
        from pragya.llm import Helper
        from pragya.safety import Safety

        self.tmp = tempfile.TemporaryDirectory()
        self.h = Helper(paths.CONTENT_DIR, paths.MODELS_DIR, paths.BIN_DIR, Safety(paths.CONTENT_DIR), log=lambda m: None)
        self.h.model = Path("gemma-4-E2B-it-Q4_0.gguf")
        self.h.ready = self.h.may_answer = True
        self.h.memory = AiMemory(Path(self.tmp.name) / "m.json")
        self.calls = 0

        def chat(q, *a, **k):
            self.calls += 1
            return "Bluetooth connects two devices without wires. We use it for earphones. Your phone can send a song to a friend's phone."
        self.h._chat = chat

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_question_gets_ai_answer_then_saved_answer(self):
        thought = []
        r = self.h.ask("what is Bluetooth", "en", None, "", on_think=lambda: thought.append(1))
        self.assertEqual(r["source"], "ai")
        self.assertIn("without wires", r["text"])
        self.assertEqual(thought, [1])
        r2 = self.h.ask("Bluetooth what is?", "en", None, "")
        self.assertTrue(r2.get("saved"))
        self.assertEqual(self.calls, 1)

    def test_written_answer_still_wins(self):
        r = self.h.ask("how do I make a folder", "en", None, "")
        self.assertEqual(r["source"], "faq")
        self.assertEqual(self.calls, 0)

    def test_teacher_removes_answer(self):
        self.h.ask("what is Bluetooth", "en", None, "")
        item = self.h.memory.to_check()[0]
        self.h.memory.review(item["id"], False)
        r = self.h.ask("what is Bluetooth", "en", None, "")
        self.assertEqual(r["source"], "none")
        self.assertEqual(self.calls, 1)

    def test_bad_or_refused_output_not_used(self):
        self.h._chat = lambda *a, **k: "**Bluetooth**:\n1. wireless"
        self.assertEqual(self.h.ask("what is bluetooth", "en", None, "")["source"], "none")
        self.h._chat = lambda *a, **k: self.h.safety.messages["unknown"]["en"]
        self.assertEqual(self.h.ask("who won the cricket world cup", "en", None, "")["source"], "none")

    def test_small_model_no_hindi_and_switch_off(self):
        self.h.model = Path("qwen2.5-1.5b-instruct-q4_k_m.gguf")
        self.assertEqual(self.h.ask("ब्लूटूथ क्या है", "hi", None, "")["source"], "none")
        self.assertEqual(self.h.ask("what is bluetooth", "en", None, "")["source"], "ai")
        self.h.may_answer = False
        self.assertEqual(self.h.ask("what is a hotspot", "en", None, "")["source"], "none")
