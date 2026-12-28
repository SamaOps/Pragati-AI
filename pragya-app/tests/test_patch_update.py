import contextlib
import hashlib
import io
import json
import shutil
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

    def builds(self, t):
        """Four releases of a small app: each changes one more file. The newest one is left in <t>/app."""
        app, lists = Path(t) / "app", Path(t) / "lists"
        (app / "ui").mkdir(parents=True); lists.mkdir()
        (app / "big.dll").write_bytes(b"x" * 10000); (app / "ui" / "old.js").write_bytes(b"gone later")
        kept = {}
        for i, v in enumerate(("0.1.17", "0.1.18", "0.1.19", "0.2.10")):
            (app / "Pragati.exe").write_bytes(v.encode()); (app / "ui" / f"new{i}.js").write_bytes(f"feature {i}".encode())
            if i == 2:
                (app / "ui" / "old.js").unlink()
            kept[v] = {p.relative_to(app).as_posix(): p.read_bytes() for p in app.rglob("*") if p.is_file()}
            if v != "0.2.10":
                (lists / f"{v}.json").write_text(json.dumps(release_files.listing(app)))
        return app, lists, kept

    def test_every_older_version_becomes_the_newest_build(self):
        with tempfile.TemporaryDirectory() as t:
            app, lists, kept = self.builds(t)
            made = release_files.make_patches(lists, app, Path(t) / "patches")
            self.assertEqual([v for v, _ in made], ["0.1.19", "0.1.18", "0.1.17"])
            want = release_files.listing(app)
            for v, _ in made:
                laptop = Path(t) / f"laptop-{v}"
                for rel, data in kept[v].items():
                    (laptop / rel).parent.mkdir(parents=True, exist_ok=True); (laptop / rel).write_bytes(data)
                base = dict(reversed(l.split("|")) for l in (Path(t) / "patches" / v / "base.txt").read_text().splitlines())
                self.assertEqual({r: str((laptop / r).stat().st_size) for r in base}, base)  # what the installer checks
                src = Path(t) / "patches" / v / "src"
                self.assertFalse((src / "big.dll").exists())
                shutil.copytree(src, laptop, dirs_exist_ok=True)
                self.assertEqual(release_files.compare(want, release_files.listing(laptop)), [], v)
                self.assertEqual(set(base) | set(release_files.listing(src)["files"]), set(want["files"]))

    def test_no_patch_when_almost_everything_changed(self):
        with tempfile.TemporaryDirectory() as t:
            app, lists, _ = self.builds(t)
            (app / "big.dll").write_bytes(b"y" * 10000)
            self.assertEqual(release_files.make_patches(lists, app, Path(t) / "patches"), [])

    def test_check_finds_a_missing_or_changed_file(self):
        with tempfile.TemporaryDirectory() as t:
            app, _, _ = self.builds(t)
            want = Path(t) / "files.json"
            want.write_text(json.dumps(release_files.listing(app)))
            (app / "models").mkdir(); (app / "models" / "m.bin").write_bytes(b"m")  # extra files are fine
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(release_files.main(["check", str(want), str(app)]), 0)
                (app / "ui" / "new3.js").unlink()
                self.assertEqual(release_files.main(["check", str(want), str(app)]), 1)


class SkippedReleasesTest(RenameToComputerDidiTest):
    def test_a_laptop_five_versions_behind_takes_its_own_small_patch(self):
        names = ["ComputerDidiSetup.exe", "files.json"] + [f"ComputerDidiUpdate-0.1.{v}-to-0.1.23.exe" for v in range(17, 23)]
        for v in range(17, 23):
            m = self.manifest(gh_assets(*names), "v0.1.23", f"0.1.{v}")
            self.assertTrue(m["url"].endswith(f"/ComputerDidiUpdate-0.1.{v}-to-0.1.23.exe")); self.assertTrue(m["patch"])
        self.assertEqual(pick_like_0_1_16(gh_assets(*names), "0.1.16"), "ComputerDidiSetup.exe")


class LockedVersionsTest(unittest.TestCase):
    def test_every_library_has_one_fixed_version(self):
        root = Path(__file__).resolve().parents[1]
        clean = lambda f: [l.split("#")[0].strip() for l in (root / f).read_text().splitlines() if l.split("#")[0].strip()]  # noqa: E731
        lock = dict(l.split("==") for l in clean("requirements-windows.lock"))
        for need in clean("requirements.txt"):
            self.assertIn(need.split(">=")[0], lock)
        self.assertIn("-c requirements-windows.lock", (root / "tools" / "build_windows.ps1").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
