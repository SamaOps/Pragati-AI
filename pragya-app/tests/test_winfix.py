import tempfile
import unittest
from pathlib import Path

from pragya import winfix
from pragya.llm import choose_model
from pragya.stt import find_whisper_model
from pragya.tts import TTS


class WinfixTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.m = Path(self.tmp.name)
        (self.m / "llm").mkdir(); (self.m / "stt" / "whisper-small").mkdir(parents=True)
        (self.m / "llm" / "gemma-4-E2B-it-Q4_0.gguf").write_bytes(b"x" * 1000)
        (self.m / "stt" / "whisper-small" / "model.bin").write_bytes(b"y" * 500)

    def tearDown(self):
        self.tmp.cleanup()

    def test_complete_copy_passes(self):
        winfix.write_manifest(self.m)
        self.assertEqual(winfix.check_models(self.m), [])

    def test_dll_error_says_what_to_install(self):
        self.assertIn("vc_redist", winfix.dll_hint(ImportError("DLL load failed while importing x: The specified module could not be found.")))
        self.assertIn("vc_redist", winfix.dll_hint("Could not find module 'ctranslate2.dll' (or one of its dependencies)."))
        self.assertEqual(winfix.dll_hint("No module named 'faster_whisper'"), "")

    def test_no_flag_emoji_in_the_screens(self):
        """Windows has no flag pictures: it shows the letters "IN" instead."""
        ui = Path(__file__).resolve().parent.parent / "ui"
        for f in [*ui.glob("*.html"), *(ui / "js").glob("*.js"), *(ui / "content").glob("*.json")]:
            self.assertNotRegex(f.read_text(encoding="utf-8"), "[\U0001F1E6-\U0001F1FF]", f.name)

    def test_half_copied_and_missing_files_are_named(self):
        winfix.write_manifest(self.m)
        (self.m / "llm" / "gemma-4-E2B-it-Q4_0.gguf").write_bytes(b"x" * 10)  # pendrive pulled out early
        (self.m / "stt" / "whisper-small" / "model.bin").unlink()
        problems = " ".join(winfix.check_models(self.m))
        self.assertIn("gemma-4-E2B-it-Q4_0.gguf", problems)
        self.assertIn("whisper-small/model.bin", problems)

    def test_no_manifest_means_no_complaint(self):
        self.assertEqual(winfix.check_models(self.m), [])

    def test_mac_leftovers_are_not_models(self):
        (self.m / "llm" / "._aaa.gguf").write_bytes(b"junk")  # sorts first: used to be picked as the AI model
        (self.m / "stt" / "._whisper-tiny").mkdir()
        (self.m / "stt" / "._whisper-tiny" / "model.bin").write_bytes(b"junk")
        (self.m / ".DS_Store").write_bytes(b"junk")
        self.assertEqual(choose_model(self.m / "llm", 8, "").name, "gemma-4-E2B-it-Q4_0.gguf")
        self.assertEqual(find_whisper_model(self.m, 8).name, "whisper-small")
        v = self.m / "voice"; v.mkdir()
        (v / "._hi.onnx").write_bytes(b"j"); (v / "._hi.onnx.json").write_bytes(b"j")
        self.assertIsNone(TTS._find_voice(v))
        winfix.write_manifest(self.m)
        self.assertNotIn(".DS_Store", " ".join(__import__("json").loads((self.m / "manifest.json").read_text())["files"]))

    def test_unblock_is_windows_only(self):
        self.assertEqual(winfix.unblock_tree(self.m, self.m, "1.0", log=lambda m: None), 0)


if __name__ == "__main__":
    unittest.main()
