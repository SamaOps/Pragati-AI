import json
import tempfile
import unittest
from pathlib import Path

from pragya.stt import STT


def whisper_dir(models: Path, name: str) -> None:
    d = models / "stt" / name; d.mkdir(parents=True); (d / "model.bin").write_bytes(b"x")


class ListenSpeedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.m = Path(self.tmp.name) / "models"
        whisper_dir(self.m, "whisper-small"); whisper_dir(self.m, "whisper-base"); whisper_dir(self.m, "whisper-tiny")
        self.speed = Path(self.tmp.name) / "listening.json"; self.logs = []

    def tearDown(self):
        self.tmp.cleanup()

    def stt(self, **kw):
        return STT(self.m, None, log=self.logs.append, ram_gb=8, speed_file=self.speed, **kw)

    def test_slow_laptop_steps_down_to_base_and_remembers(self):
        s = self.stt()
        self.assertEqual(s._whisper_path.name, "whisper-small")
        for _ in range(4):
            s._note_speed(9.0, 3.0)  # 3 s of work per second of speech
        self.assertEqual(s._whisper_path.name, "whisper-base")  # not tiny: too weak for Hindi
        self.assertEqual(json.loads(self.speed.read_text())["whisper"], "whisper-base")
        self.assertEqual(self.stt()._whisper_path.name, "whisper-base")  # next start begins with it

    def test_fast_laptop_and_one_slow_hearing_do_not_switch(self):
        s = self.stt()
        for w in (1.0, 1.2, 8.0, 1.1):
            s._note_speed(w, 3.0)
        self.assertEqual(s._whisper_path.name, "whisper-small")

    def test_teacher_choice_is_never_switched(self):
        s = self.stt(whisper_model="whisper-small")
        for _ in range(8):
            s._note_speed(9.0, 3.0)
        self.assertEqual(s._whisper_path.name, "whisper-small")

    def test_no_smaller_model_logs_a_hint_once(self):
        for d in ("whisper-base", "whisper-tiny"):
            (self.m / "stt" / d / "model.bin").unlink(); (self.m / "stt" / d).rmdir()
        s = self.stt()
        for _ in range(8):
            s._note_speed(9.0, 3.0)
        self.assertEqual(s._whisper_path.name, "whisper-small")
        self.assertEqual(sum("whisper-base" in l for l in self.logs), 1)


if __name__ == "__main__":
    unittest.main()


class ModelFitTest(unittest.TestCase):
    def test_big_model_is_not_loaded_on_a_4gb_laptop(self):
        from pragya.llm import choose_model
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            with open(d / "gemma-4-E2B-it-Q4_0.gguf", "wb") as f:
                f.truncate(2_840_000_000)  # sparse: takes no real disk space
            self.assertIsNone(choose_model(d, 3.8))  # 4 GB laptop: answer bank + online, no freeze
            self.assertEqual(choose_model(d, 7.8).name, "gemma-4-E2B-it-Q4_0.gguf")
            with open(d / "qwen2.5-1.5b-instruct-q4_k_m.gguf", "wb") as f:
                f.truncate(1_100_000_000)
            self.assertEqual(choose_model(d, 3.8).name, "qwen2.5-1.5b-instruct-q4_k_m.gguf")
