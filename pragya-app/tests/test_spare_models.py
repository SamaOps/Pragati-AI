"""A spare Whisper model that was not copied is no reason to warn the classroom; a missing needed file is."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pragya.winfix import check_models, spare_whispers, write_manifest


class SpareModelsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.m = Path(tmp.name)
        for rel in ("stt/whisper-base/model.bin", "stt/whisper-base/config.json", "stt/whisper-small/model.bin", "stt/silero_vad.onnx"):
            (self.m / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.m / rel).write_bytes(b"12345")
        write_manifest(self.m)

    def warnings(self):
        return check_models(self.m, ignore=spare_whispers(self.m))

    def drop(self, *rels):
        for r in rels: (self.m / r).unlink()

    def test_spare_not_copied_is_quiet(self):
        self.assertEqual((self.warnings(), spare_whispers(self.m)), ([], []))
        self.drop("stt/whisper-base/model.bin", "stt/whisper-base/config.json")
        self.assertEqual(self.warnings(), [])
        self.assertEqual(spare_whispers(self.m), ["stt/whisper-base"])
        self.assertTrue(check_models(self.m), "the full check for the team still names it")

    def test_real_problems_still_warn(self):
        self.drop("stt/whisper-base/model.bin")  # half a folder: the copy was cut off
        self.assertIn("whisper-base/model.bin", self.warnings()[0])
        self.drop("stt/whisper-base/config.json", "stt/whisper-small/model.bin")  # no Whisper at all
        self.assertIn("3 model file(s) missing", self.warnings()[0])

    def test_other_files_still_warn(self):
        self.drop("stt/whisper-base/model.bin", "stt/whisper-base/config.json", "stt/silero_vad.onnx")
        self.assertIn("1 model file(s) missing, e.g. stt/silero_vad.onnx", self.warnings()[0])

    def test_the_app_starts_and_says_it_only_in_the_log(self):
        from pragya import api as api_mod
        self.drop("stt/whisper-base/model.bin", "stt/whisper-base/config.json")
        logs = []
        a = api_mod.Api.__new__(api_mod.Api)
        a._sync = a._updater = mock.Mock()
        a._log = logs.append
        with mock.patch.object(api_mod.paths, "MODELS_DIR", self.m), mock.patch.object(api_mod.threading, "Thread"):
            a._start_background()
        self.assertEqual(a._setup_problems, [])
        self.assertTrue(any("whisper-base not copied" in m for m in logs), logs)


if __name__ == "__main__":
    unittest.main()
