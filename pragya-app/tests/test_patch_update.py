import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pragya import __version__, updater

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import release_files  # noqa: E402


class Resp(io.BytesIO):
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False


FULL, SMALL = b"MZ-full" * 1000, b"MZ-patch"


def release(with_patch=True):
    assets = [{"name": "PragatiSetup.exe", "url": "https://api/full", "digest": "sha256:" + hashlib.sha256(FULL).hexdigest()}]
    if with_patch:
        assets.append({"name": f"PragatiPatch-{__version__}-to-99.0.0.exe", "url": "https://api/patch",
                       "digest": "sha256:" + hashlib.sha256(SMALL).hexdigest()})
        assets.append({"name": "PragatiPatch-0.0.1-to-99.0.0.exe", "url": "https://api/other", "digest": "sha256:00"})
    return {"tag_name": "v99.0.0", "assets": assets}


class PatchUpdateTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp()); self.got = []

    def run_update(self, rel):
        def serve(req, timeout=0):
            if req.full_url.endswith("/releases/latest"):
                return Resp(json.dumps(rel).encode())
            self.got.append(req.full_url)
            return Resp({"https://api/full": FULL, "https://api/patch": SMALL}[req.full_url])
        up = updater.AutoUpdater(self.base, self.base / "ui", {"update_github_repo": "x/y"}, log=lambda *_: None)
        with patch("pragya.updater._OPENER.open", side_effect=serve):
            return up.check_and_apply()

    def test_laptop_on_the_base_version_downloads_only_the_patch(self):
        res = self.run_update(release())
        self.assertEqual(res["status"], "installer_ready")
        self.assertEqual(self.got, ["https://api/patch"])
        self.assertEqual(Path(res["installer_path"]).read_bytes(), SMALL)
        self.assertTrue(Path(res["installer_path"] + ".patch").exists())

    def test_no_matching_patch_means_full_installer(self):
        res = self.run_update(release(with_patch=False))
        self.assertEqual(self.got, ["https://api/full"])
        self.assertFalse(Path(res["installer_path"] + ".patch").exists())

    def test_a_patch_that_keeps_failing_falls_back_to_full(self):
        res = self.run_update(release())
        ran = []
        for _ in range(updater.START_TRIES):
            updater.install_staged_at_start(self.base, log=lambda *_: None, launch=ran.append)
        self.assertFalse(updater.install_staged_at_start(self.base, log=lambda *_: None, launch=ran.append))
        self.assertTrue((self.base / "updates" / "no-patch-99.0.0").exists())
        self.got.clear()
        self.run_update(release())
        self.assertEqual(self.got, ["https://api/full"])


class ReleaseFilesTest(unittest.TestCase):
    def test_patch_holds_only_changed_files(self):
        with tempfile.TemporaryDirectory() as t:
            app = Path(t) / "app"; (app / "_internal" / "ui").mkdir(parents=True); (app / "models").mkdir()
            (app / "Pragati.exe").write_bytes(b"v1"); (app / "_internal" / "big.dll").write_bytes(b"x" * 10000)
            (app / "_internal" / "ui" / "core.js").write_bytes(b"old"); (app / "models" / "m.bin").write_bytes(b"m")
            old = release_files.listing(app)
            self.assertNotIn("models/m.bin", old["files"])  # models come from the pendrive
            (app / "Pragati.exe").write_bytes(b"v2"); (app / "_internal" / "ui" / "core.js").write_bytes(b"new!")
            (app / "_internal" / "ui" / "chat.js").write_bytes(b"added")
            out = Path(t) / "patch"
            small, full = release_files.diff(old, app, out)
            got = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
            self.assertEqual(got, ["Pragati.exe", "_internal/ui/chat.js", "_internal/ui/core.js"])
            self.assertLess(small, release_files.WORTH_IT * full)


if __name__ == "__main__":
    unittest.main()
