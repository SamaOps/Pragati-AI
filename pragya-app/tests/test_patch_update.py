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


def gh_assets(*names):
    """Release files as GitHub's API lists them: sorted by name."""
    return [{"name": n, "url": f"https://api/{n}", "digest": "sha256:" + "a" * 64} for n in sorted(names, key=str.lower)]


def pick_like_0_1_16(assets, version):
    """The asset choice of the updater shipped in 0.1.16 and older (copied unchanged): what laptops still on
    an old version do when they see a release with the new Computer Didi file names."""
    by_name = {a["name"]: a for a in assets}
    patch_ = by_name.get(f"PragatiPatch-{version}-to-X.exe")
    if patch_:
        return patch_["name"]
    exes = [a for a in assets if a["name"].lower().endswith(".exe") and not a["name"].lower().startswith("pragatipatch")]
    exes.sort(key=lambda a: not a["name"].lower().startswith("pragatisetup"))
    return exes[0]["name"] if exes else None


class RenameToComputerDidiTest(unittest.TestCase):
    """Release files renamed to ComputerDidi* (0.1.17): every laptop, old or new, must still update."""
    def manifest(self, assets, tag, version):
        rel = json.dumps({"tag_name": tag, "assets": assets}).encode()
        up = updater.AutoUpdater(Path(tempfile.mkdtemp()), Path("ui"), {"update_github_repo": "x/y"}, log=lambda *_: None)
        with patch("pragya.updater._OPENER.open", side_effect=lambda req, timeout=0: Resp(rel)), \
             patch("pragya.updater.__version__", version):
            return up._github_manifest()

    V17 = ("ComputerDidiSetup.exe", "ComputerDidiSetup.exe.sha256", "files.json")  # no patch: 0.1.16 had other names
    V18 = V17 + ("ComputerDidiUpdate-0.1.17-to-0.1.18.exe", "ComputerDidiUpdate-0.1.17-to-0.1.18.exe.sha256")

    def test_old_laptops_take_the_full_installer(self):
        # 0.1.16 (or older, e.g. a laptop that stayed offline) sees 0.1.17, and later 0.1.18 with a patch it can't use
        self.assertEqual(pick_like_0_1_16(gh_assets(*self.V17), "0.1.16"), "ComputerDidiSetup.exe")
        self.assertEqual(pick_like_0_1_16(gh_assets(*self.V18), "0.1.15"), "ComputerDidiSetup.exe")

    def test_new_updater_full_and_patch(self):
        m = self.manifest(gh_assets(*self.V17), "v0.1.17", "0.1.16")
        self.assertTrue(m["url"].endswith("/ComputerDidiSetup.exe")); self.assertFalse(m["patch"])
        m = self.manifest(gh_assets(*self.V18), "v0.1.18", "0.1.17")
        self.assertTrue(m["url"].endswith("/ComputerDidiUpdate-0.1.17-to-0.1.18.exe")); self.assertTrue(m["patch"])
        m = self.manifest(gh_assets(*self.V18), "v0.1.18", "0.1.16")  # skipped 0.1.17: the patch is not for it
        self.assertTrue(m["url"].endswith("/ComputerDidiSetup.exe")); self.assertFalse(m["patch"])

    def test_old_release_names_still_work(self):
        m = self.manifest(gh_assets("PragatiSetup.exe", "PragatiPatch-0.1.15-to-0.1.16.exe", "files.json"), "v0.1.16", "0.1.15")
        self.assertTrue(m["url"].endswith("/PragatiPatch-0.1.15-to-0.1.16.exe")); self.assertTrue(m["patch"])
        m = self.manifest(gh_assets("PragatiSetup.exe", "PragatiPatch-0.1.15-to-0.1.16.exe"), "v0.1.16", "0.1.14")
        self.assertTrue(m["url"].endswith("/PragatiSetup.exe"))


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
