"""Auto-update in a school: many laptops behind one internet connection, laptops that refuse the installer, and the
"Update now" button."""
import hashlib
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pragya import updater
from pragya.api import Api

FULL, SMALL = b"MZ-full" * 1000, b"MZ-small"
WEB = "https://github.com/x/y/releases"


class Resp(io.BytesIO):
    status = 200

    def __init__(self, data=b"", url=""):
        super().__init__(data)
        self._url = url

    def geturl(self): return self._url
    def __enter__(self): return self
    def __exit__(self, *a): return False


class SchoolCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base, self.asked, self.logs, self.now = Path(tmp.name), [], [], [1_800_000_000.0]
        self.upd = self.base / "updates"
        self.files = {"ComputerDidiSetup.exe": FULL}
        for p in (patch("pragya.updater.__version__", "0.1.0"), patch("pragya.updater.time.time", lambda: self.now[0])):
            p.start()
            self.addCleanup(p.stop)

    def updater(self, **cfg):
        return updater.AutoUpdater(self.base, self.base / "ui", {"update_github_repo": "x/y", **cfg}, log=self.logs.append)

    def serve(self, req, timeout=0):
        url = req.full_url
        self.asked.append(url)
        if url.startswith("https://api.github.com"):
            raise urllib.error.HTTPError(url, 403, "rate limit exceeded", {}, None)
        if url == f"{WEB}/latest":
            return Resp(b"<html>", f"{WEB}/tag/v9.0.0")
        name = url.removeprefix(f"{WEB}/download/v9.0.0/")
        data = self.files.get(name.removesuffix(".sha256"))
        if data is None:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return Resp(f"{hashlib.sha256(data).hexdigest()}  {name}".encode() if name.endswith(".sha256") else data)

    def check(self, up=None, **kw):
        with patch("pragya.updater._OPENER.open", side_effect=self.serve):
            return (up or self.updater()).check_and_apply(**kw)

    def start(self):
        ran = []
        return updater.install_staged_at_start(self.base, log=self.logs.append, launch=ran.append)

    def downloads(self):
        return [u for u in self.asked if u.endswith(".exe")]


class BusyGitHubTests(SchoolCase):
    def test_hourly_limit_reached_still_updates(self):
        res = self.check()
        self.assertEqual(res["status"], "installer_ready")
        self.assertEqual(Path(res["installer_path"]).read_bytes(), FULL)

    def test_the_small_update_is_taken_when_there_is_one(self):
        self.files["ComputerDidiUpdate-0.1.0-to-9.0.0.exe"] = SMALL
        res = self.check()
        self.assertEqual(Path(res["installer_path"]).read_bytes(), SMALL)
        self.assertTrue(Path(res["installer_path"] + ".patch").exists())

    def test_up_to_date_downloads_nothing(self):
        with patch("pragya.updater.__version__", "9.0.0"):
            self.assertEqual(self.check()["status"], "up_to_date")
        self.assertEqual(self.downloads(), [])

    def test_a_wrong_checksum_is_never_installed(self):
        real = self.serve
        self.serve = lambda req, timeout=0: Resp(b"MZ-other") if req.full_url.endswith(".exe") else real(req)
        self.assertEqual(self.check()["status"], "offline_or_error")
        self.assertEqual(list(self.upd.glob("*.exe")), [])

    def test_fewer_questions_once_our_server_tells_the_version(self):
        up = self.updater()
        up.wake(server_version="0.1.0")
        self.assertTrue(up._server_told)
        self.assertGreater(updater.RECHECK_TOLD_S, updater.RECHECK_S)
        self.assertGreater(len({updater._spread(3600) for _ in range(20)}), 1)  # not all at the same moment


class RefusedInstallerTests(SchoolCase):
    def fail_to_install(self):
        for _ in range(updater.START_TRIES):
            self.assertTrue(self.start())
        self.assertFalse(self.start())

    def test_not_downloaded_again_and_tried_later(self):
        self.check()
        self.fail_to_install()
        res = self.check()
        self.assertEqual(res["status"], "install_failed")
        self.assertIn("did not install", res["error"])
        self.assertEqual(len(self.downloads()), 1)
        self.now[0] += 1 * 86400 + 60  # the next day: tried again with the same file
        self.fail_to_install()
        self.now[0] += 2 * 86400       # the second time it waits 3 days
        self.assertFalse(self.start())
        self.now[0] += 1 * 86400 + 60
        self.assertTrue(self.start())
        self.assertEqual(len(self.downloads()), 1)

    def test_taken_by_the_antivirus(self):
        Path(self.check()["installer_path"]).unlink()
        for _ in range(3):
            self.assertEqual(self.check()["status"], "install_failed")
        self.assertEqual(len(self.downloads()), 1)
        self.now[0] += 86400 + 60
        self.assertEqual(self.check()["status"], "installer_ready")

    def test_a_person_asking_now_is_not_held_back(self):
        self.check()
        self.fail_to_install()
        with patch.object(updater.AutoUpdater, "launch_staged", return_value=True) as go:
            self.assertEqual(self.check(launch_installer=True)["status"], "installer_ready")
        go.assert_called_once()

    def test_a_wrong_laptop_clock_does_not_hold_it_for_years(self):
        self.check()
        self.fail_to_install()
        self.now[0] -= 400 * 86400
        self.assertEqual(self.check()["status"], "installer_ready")

    def test_the_mark_goes_away_once_it_is_installed(self):
        self.check()
        self.fail_to_install()
        with patch("pragya.updater.__version__", "9.0.0"):
            self.start()
        self.assertEqual(list(self.upd.glob("failed-*")), [])

    def test_only_a_newer_release_wakes_it(self):
        up = self.updater()
        up.state.update(status="install_failed", latest="9.0.0")
        up.wake(force=True, server_version="9.0.0")
        self.assertFalse(up._wake.is_set())
        up.wake(force=True, server_version="9.0.1")
        self.assertTrue(up._wake.is_set())


class UpdateNowButtonTests(SchoolCase):
    def api(self, status):
        api = Api.__new__(Api)
        api._updater, api._window = self.updater(), SimpleNamespace(destroy=Mock())
        api._updater.state.update(status=status, latest="9.0.0", installer_path=str(self.base / "Pragati-Setup-9.0.0.exe"))
        return api

    def test_nothing_happens_when_no_update_is_ready(self):
        for status in ("idle", "downloading", "up_to_date", "install_failed"):
            api = self.api(status)
            self.assertFalse(api.update_ready()["ready"])
            with patch("pragya.api.threading.Timer") as t:
                self.assertFalse(api.install_update()["ok"])
            t.assert_not_called()
            self.assertFalse(api._updater.reopen)

    def test_it_closes_the_window_and_the_installer_opens_the_app_again(self):
        api = self.api("installer_ready")
        with patch("pragya.api.threading.Timer") as t:
            self.assertTrue(api.install_update()["ok"])
        self.assertIs(t.call_args.args[1], api._window.destroy)
        Path(api._updater.state["installer_path"]).write_bytes(FULL)
        for reopen in (True, False):
            api._updater.reopen = reopen
            api._updater.state["status"] = "installer_ready"
            with patch("pragya.updater.os.name", "nt"), patch("pragya.updater.subprocess.Popen") as run:
                self.assertTrue(api._updater.launch_staged())
            self.assertEqual("/STARTAPP" in str(run.call_args.args[0]), reopen)
            self.assertEqual("/VERYSILENT" in str(run.call_args.args[0]), not reopen)


if __name__ == "__main__":
    unittest.main()
