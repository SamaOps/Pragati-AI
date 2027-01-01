"""
Production auto-updater: when online, finds the newest release, verifies SHA-256,
and atomically applies content-pack updates or stages/launches a Windows installer (.exe).

Two sources (pragya.config.json):
  "update_github_repo": "owner/repo"  -> the latest GitHub release (its ComputerDidiSetup.exe asset; PragatiSetup.exe before 0.1.17).
                                          Private repo: set "update_token" to a read-only token.
  "update_manifest_url": "https://..." -> a JSON manifest {version, installer_url|content_url, sha256}.

Completely silent and non-blocking when the laptop is offline.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from . import __version__


def _ver_tuple(v: str) -> tuple[int, ...]:
    parts = []
    for seg in str(v or "0").strip().lstrip("v").split("."):
        num = "".join(ch for ch in seg if ch.isdigit())
        parts.append(int(num or 0))
    return tuple(parts)


GITHUB_API = "https://api.github.com"
GITHUB_WEB = "https://github.com"  # its ordinary pages: no "60 questions an hour per internet connection" limit
CHUNK = 1 << 20  # downloads and hashes go 1 MB at a time: the installer is ~250 MB, laptops have 4 GB
SETUP_PREFIX = "Pragati-Setup-"  # the downloaded copy inside updates\ (internal: kept so older downloads are tidied)
# Release asset names, the preferred first. Older releases (up to 0.1.16) used the Pragati* names.
SETUP_NAMES = ("ComputerDidiSetup", "PragatiSetup")
# Patches are "ComputerDidiUpdate-*": GitHub lists files by name, so they come after ComputerDidiSetup.exe and the
# updater of 0.1.16 and older (which takes the first .exe not called PragatiPatch*) still picks the full installer.
PATCH_NAMES = ("ComputerDidiUpdate", "PragatiPatch")
# After a failed check, try again after 5, 15, 30, then every 60 minutes (school wifi comes and goes).
RETRY_S = (300, 900, 1800, 3600)
RECHECK_S = 3600  # up to date: look again every hour while the app stays open (a new release reaches laptops the same day)
RECHECK_TOLD_S = 6 * 3600  # our own server names the newest version at every upload: asking GitHub is then only a backup
HOLD_DAYS = (1, 3, 7)  # a full installer that does not install on this laptop: wait this long before trying it again


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest().lower()


START_TRIES = 2  # installs at start before Pragati gives up on a staged installer


def _spread(seconds: float) -> float:
    """A little earlier or later on each laptop, so a whole computer lab does not ask at the same moment."""
    return seconds * random.uniform(0.85, 1.15)


def _hold_file(updates: Path, version: str) -> Path:
    return Path(updates) / f"failed-{version}.json"


def _failures(updates: Path, version: str) -> tuple[int, float]:
    """(how often this version failed to install here, seconds until it may be tried again)."""
    try:
        d = json.loads(_hold_file(updates, version).read_text(encoding="utf-8"))
        times, left = int(d["times"]), float(d["until"]) - time.time()
    except (OSError, ValueError, KeyError, TypeError):
        return 0, 0.0
    return times, left if 0 < left <= HOLD_DAYS[-1] * 86400 + 3600 else 0.0  # a wrong laptop clock must not hold it for years


def _hold(updates: Path, version: str) -> int:
    """This version did not install: wait before the next try. Returns the days to wait."""
    times = _failures(updates, version)[0] + 1
    days = HOLD_DAYS[min(times, len(HOLD_DAYS)) - 1]
    try:
        _hold_file(updates, version).write_text(json.dumps({"times": times, "until": time.time() + days * 86400}), encoding="utf-8")
    except OSError:
        pass
    return days


def _count_try(exe: Path) -> int:
    """One more start of this installer; the count goes away with the installer once the new version runs."""
    f = exe.with_name(exe.name + ".tries")
    try:
        n = int(f.read_text(encoding="utf-8").strip() or 0) + 1
    except (OSError, ValueError):
        n = 1
    try:
        f.write_text(str(n), encoding="utf-8")
    except OSError:
        pass
    return n


def _staged_version(path: Path) -> str:
    return path.name[len(SETUP_PREFIX):-len(".exe")] if path.name.startswith(SETUP_PREFIX) else ""


def install_staged_at_start(install_dir: Path, log: Callable[[str], None] = print, launch=None) -> bool:
    """At app start: if an earlier run downloaded and verified a newer installer, install it now and return
    True (the caller exits; the installer starts Pragati again). Laptops are usually switched off, not closed
    with the app's own exit, so waiting for "on exit" alone could keep an update waiting for weeks.
    Also deletes installers that are not newer than this version."""
    updates = Path(install_dir) / "updates"
    if not updates.is_dir():
        return False
    for part in updates.glob(f"{SETUP_PREFIX}*.exe.part"):  # unfinished downloads of versions now superseded
        if _ver_tuple(_staged_version(part.with_suffix(""))) <= _ver_tuple(__version__):
            part.unlink(missing_ok=True)
    for f in updates.glob("failed-*.json"):  # it did install in the end
        if _ver_tuple(f.stem[len("failed-"):]) <= _ver_tuple(__version__):
            f.unlink(missing_ok=True)
    best = None
    for exe in updates.glob(f"{SETUP_PREFIX}*.exe"):
        ver = _staged_version(exe)
        if _ver_tuple(ver) <= _ver_tuple(__version__):
            for old in (exe, exe.with_name(exe.name + ".sha256"), exe.with_name(exe.name + ".part"), exe.with_name(exe.name + ".tries"),
                        exe.with_name(exe.name + ".patch")):
                try:
                    old.unlink()
                except OSError:
                    pass
            continue
        if best is None or _ver_tuple(ver) > _ver_tuple(_staged_version(best)):
            best = exe
    if best is None or os.name != "nt" and launch is None:
        return False
    if _failures(updates, _staged_version(best))[1]:
        return False  # it failed here before: Pragati starts normally until the waiting days are over
    side = best.with_name(best.name + ".sha256")
    try:
        want = side.read_text(encoding="utf-8").split()[0].strip().lower()
        if _sha256_file(best) != want:
            raise ValueError("installer does not match its checksum")
    except (OSError, IndexError, ValueError) as e:
        log(f"updater: staged {best.name} not usable ({e}); it will be downloaded again")
        for bad in (best, side):
            try:
                bad.unlink()
            except OSError:
                pass
        return False
    # If this installer already ran at start and Pragati is still the old version, it failed (blocked by Windows,
    # cancelled, laptop switched off). Do not try forever: that would close Pragati at every start.
    tries_file = best.with_name(best.name + ".tries")
    try:
        tries = int(tries_file.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        tries = 0
    if tries >= START_TRIES:
        is_patch = best.with_name(best.name + ".patch")
        if not is_patch.exists():
            # The file is good (checksum above), this laptop refuses it. Keep it: downloading ~220 MB again changes nothing.
            days = _hold(updates, _staged_version(best))
            tries_file.unlink(missing_ok=True)
            log(f"updater: {best.name} did not install after {tries} tries; Pragati starts normally, next try in {days} day(s)")
            return False
        log(f"updater: {best.name} did not install after {tries} tries; Pragati starts normally (it will take the full installer)")
        try:  # next time take the full installer for this version
            (updates / f"no-patch-{_staged_version(best)}").write_text("1", encoding="utf-8")
        except OSError:
            pass
        for bad in (best, side, tries_file, is_patch):
            try:
                bad.unlink()
            except OSError:
                pass
        return False
    _count_try(best)
    log(f"updater: installing {best.name} at start (try {tries + 1} of {START_TRIES})")
    # /SILENT shows a small progress window, so nobody thinks the laptop is stuck; /STARTAPP opens Pragati after.
    args = [str(best), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/STARTAPP"]
    if launch is not None:
        launch(args)
    else:
        subprocess.Popen(args, creationflags=0x00000008, close_fds=True)  # DETACHED_PROCESS
    return True


class _DropAuthOnHostChange(urllib.request.HTTPRedirectHandler):
    """GitHub sends asset downloads to a signed storage URL on another host: never forward the token there
    (it would leak, and the storage host rejects a request carrying two kinds of credentials)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            for k in [h for h in new.headers if h.lower() == "authorization"]:
                del new.headers[k]
            new.unredirected_hdrs.pop("Authorization", None)
        return new


_OPENER = urllib.request.build_opener(_DropAuthOnHostChange)


class AutoUpdater:
    def __init__(self, install_dir: Path, ui_dir: Path, config: dict | None = None, log: Callable[[str], None] = print):
        self.install_dir = Path(install_dir)
        self.ui_dir = Path(ui_dir)
        self.cfg = config or {}
        self.log = log
        self.manifest_url = (os.environ.get("PRAGYA_UPDATE_URL") or self.cfg.get("update_manifest_url") or "").strip()
        default_repo = "" if self.manifest_url else "SamaOps/Pragati-AI"
        repo_val = os.environ.get("PRAGYA_UPDATE_REPO") if "PRAGYA_UPDATE_REPO" in os.environ else self.cfg.get("update_github_repo", default_repo)
        self.github_repo = str(repo_val or "").strip().strip("/")
        self.github_api = (os.environ.get("PRAGYA_GITHUB_API") or GITHUB_API).rstrip("/")  # tests point this elsewhere
        self.github_web = (os.environ.get("PRAGYA_GITHUB_WEB") or GITHUB_WEB).rstrip("/")
        self._server_told = False  # our server said at an upload which version is the newest
        self.reopen = False  # "Update now" was tapped: the installer opens Pragati again when it is done
        self.token = (os.environ.get("PRAGYA_UPDATE_TOKEN") or self.cfg.get("update_token") or "").strip()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self.state = {
            "configured": bool(self.manifest_url or self.github_repo),
            "source": f"github:{self.github_repo}" if self.github_repo else self.manifest_url,
            "current": __version__,
            "latest": __version__,
            "available": False,
            "applied": False,
            "installer_path": "",
            "status": "idle",
            "error": "",
        }

    def start(self) -> None:
        if not (self.manifest_url or self.github_repo):
            self.log("updater: disabled (no update_github_repo or update_manifest_url configured)")
            return
        if not getattr(sys, "frozen", False):
            # `python -m pragya`: would download ~200 MB into the source folder and, on exit, install it over
            # the Pragati already on this laptop. Only the installed app updates itself.
            self.log("updater: off when running from source")
            return

        def run():
            wait, fails = random.uniform(10.0, 60.0), 0
            while not self._stop.is_set():
                woken = self._wake.wait(wait)
                self._wake.clear()
                if self._stop.is_set():
                    return
                if woken:
                    fails = 0
                st = self.check_and_apply()["status"]
                if st in ("installer_ready", "installer_launched", "updated", "available_manual"):
                    return  # done until the next start
                if st == "up_to_date":
                    wait, fails = _spread(RECHECK_TOLD_S if self._server_told else RECHECK_S), 0
                elif st == "install_failed":  # only a newer release can help before the waiting days are over
                    wait, fails = _spread(RECHECK_TOLD_S), 0
                else:
                    wait = RETRY_S[min(fails, len(RETRY_S) - 1)]
                    fails += 1

        threading.Thread(target=run, name="updater", daemon=True).start()

    def wake(self, force: bool = False, server_version: str = "") -> None:
        """Check now (e.g., when SyncManager proves internet is available or reports a newer version)."""
        st = self.state.get("status")
        self._server_told = self._server_told or bool(server_version)
        if st == "install_failed" and _ver_tuple(server_version) > _ver_tuple(self.state.get("latest") or "0"):
            self._wake.set()
        elif st in ("idle", "offline_or_error") or (force and st == "up_to_date"):
            self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def launch_staged(self, delay_s: float = 2.0) -> bool:
        """Launch a verified staged Windows installer silently (called on app exit or teacher trigger)."""
        exe_str = str(self.state.get("installer_path") or "")
        if os.name != "nt" or self.state.get("status") != "installer_ready" or not os.path.isfile(exe_str):
            return False
        flags = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /FORCECLOSEAPPLICATIONS"
        if self.reopen:  # somebody is waiting in front of the laptop: show the small progress window, then open Pragati
            flags = flags.replace("/VERYSILENT", "/SILENT") + " /STARTAPP"
            _count_try(Path(exe_str))
        wait = max(0, int(delay_s))
        if wait > 0:
            # One string, not a list: a list turns the inner quotes into \" which cmd cannot read, so the
            # installer never started. Full path: another "timeout" (Git's) may come first in PATH.
            timeout = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "timeout.exe")
            cmd = f'cmd /s /c ""{timeout}" /t {wait} /nobreak >nul & "{exe_str}" {flags}"'
        else:
            cmd = [exe_str, *flags.split()]
        subprocess.Popen(
            cmd,
            creationflags=0x08000000 | 0x00000008,  # CREATE_NO_WINDOW | DETACHED_PROCESS
            close_fds=True,
        )
        self.state["applied"] = True
        self.state["status"] = "installer_launched"
        self.log(f"updater: launched installer {os.path.basename(exe_str)}")
        return True

    def _request(self, url: str, accept: str = "", extra: dict | None = None) -> urllib.request.Request:
        headers = {"User-Agent": f"PragatiAI/{__version__}", **(extra or {})}
        if accept:
            headers["Accept"] = accept
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return urllib.request.Request(url, headers=headers)

    def _open(self, url: str, timeout: float, accept: str = "", extra: dict | None = None):
        try:
            return _OPENER.open(self._request(url, accept, extra), timeout=timeout)
        except urllib.error.HTTPError as e:
            # An expired or revoked token is refused even for a public repo: try once without it.
            if e.code in (401, 403) and self.token and self.github_repo:
                self.log(f"updater: token refused (HTTP {e.code}); trying without it")
                self.token = ""
                return _OPENER.open(self._request(url, accept, extra), timeout=timeout)
            raise

    def _get(self, url: str, timeout: float, accept: str = "") -> bytes:
        with self._open(url, timeout, accept) as r:
            return r.read()

    def _download(self, url: str, accept: str, dest: Path) -> str:
        """Stream `url` into `dest` (a .part file), continuing a download an earlier try left unfinished.
        Returns the SHA-256 of the whole file. Never holds the file in memory."""
        have = dest.stat().st_size if dest.is_file() else 0
        h = hashlib.sha256()
        try:
            resp = self._open(url, 60.0, accept, {"Range": f"bytes={have}-"} if have else None)
        except urllib.error.HTTPError as e:
            if e.code == 416:  # the saved part is already complete or wrong: start again from zero
                dest.unlink(missing_ok=True)
            raise
        with resp as r:
            if have and getattr(r, "status", 200) != 206:  # the server sent the whole file again
                have = 0
            if have:
                with open(dest, "rb") as f:
                    for block in iter(lambda: f.read(CHUNK), b""):
                        h.update(block)
            hdrs = getattr(r, "headers", None)
            cl_raw = hdrs.get("Content-Length") if hdrs else None
            expected_len = int(cl_raw) if (cl_raw and str(cl_raw).isdigit()) else None
            received = 0
            with open(dest, "ab" if have else "wb") as out:
                while True:
                    block = r.read(CHUNK)
                    if not block:
                        break
                    out.write(block)
                    out.flush()
                    h.update(block)
                    received += len(block)
            if expected_len is not None and received < expected_len:
                raise ConnectionError(f"incomplete download: {have + received} of {have + expected_len} bytes")
        return h.hexdigest().lower()

    def _github_manifest(self) -> dict:
        """Turn the latest GitHub release into the same shape as a manifest file."""
        api = f"{self.github_api}/repos/{self.github_repo}/releases/latest"
        try:
            rel = json.loads(self._get(api, 10.0, "application/vnd.github+json").decode("utf-8"))
        except urllib.error.HTTPError as e:
            # GitHub answers only 60 questions an hour per internet connection, and a school has one for all its
            # laptops. The ordinary release page has no such limit (public repo only, so never with a token).
            if e.code not in (403, 429) or self.token:
                raise
            return self._web_manifest()
        assets = rel.get("assets") or []
        by_name = {str(a.get("name") or ""): a for a in assets}
        out_ver = str(rel.get("tag_name") or "").lstrip("vV")
        # A small patch made from exactly this version (a few MB instead of ~250 MB), unless one failed here before.
        # Release files are named ComputerDidi* from 0.1.17; the Pragati* names of older releases are still understood.
        patch = next((by_name[n] for n in (f"{p}-{__version__}-to-{out_ver}.exe" for p in PATCH_NAMES) if n in by_name), None)
        if patch and not (self.install_dir / "updates" / f"no-patch-{out_ver}").exists():
            exes = [patch]
        else:
            low = lambda a: str(a.get("name", "")).lower()  # noqa: E731
            exes = [a for a in assets if low(a).endswith(".exe") and not low(a).startswith(tuple(n.lower() for n in PATCH_NAMES))]
            full = [n.lower() + ".exe" for n in SETUP_NAMES]
            exes.sort(key=lambda a: full.index(low(a)) if low(a) in full else len(full))
        zips = [a for a in assets if str(a.get("name", "")).lower().endswith(".zip")]
        asset = (exes or zips or [None])[0]
        out = {"version": str(rel.get("tag_name") or "").lstrip("vV")}
        if not asset:
            return out
        sha = str(asset.get("digest") or "")  # GitHub fills this in: "sha256:<hex>"
        sha = sha.split(":", 1)[1] if sha.lower().startswith("sha256:") else ""
        side = by_name.get(f"{asset.get('name')}.sha256")
        if not sha and side:  # fallback: a "<asset>.sha256" file next to it
            raw = self._get(side["url"], 10.0, "application/octet-stream").decode("utf-8", "replace")
            sha = (raw.split() or [""])[0]
        # The API asset URL works for private repos too (with the token); the browser URL does not, but it does not
        # count against the hourly limit.
        out["url"] = str((not self.token and asset.get("browser_download_url")) or asset.get("url") or "")
        out["type"] = "installer" if asset in exes else "content"
        out["patch"] = bool(patch) and asset is patch
        out["sha256"] = sha
        out["_accept"] = "application/octet-stream"
        return out

    def _web_manifest(self) -> dict:
        """The same answer as _github_manifest from GitHub's ordinary pages: /releases/latest leads to the newest tag,
        and every release file has its checksum next to it."""
        base = f"{self.github_web}/{self.github_repo}/releases"
        with self._open(f"{base}/latest", 15.0) as r:
            m = re.search(r"/releases/tag/([^/?#]+)$", str(r.geturl()))
        if not m:
            raise ValueError("the newest release was not found on GitHub's page")
        tag = urllib.parse.unquote(m.group(1))
        ver = tag.lstrip("vV")
        out = {"version": ver}
        if _ver_tuple(ver) <= _ver_tuple(__version__):
            return out
        small = [] if (self.install_dir / "updates" / f"no-patch-{ver}").exists() else [f"{PATCH_NAMES[0]}-{__version__}-to-{ver}.exe"]
        for name in [*small, f"{SETUP_NAMES[0]}.exe"]:
            url = f"{base}/download/{urllib.parse.quote(tag)}/{name}"
            try:
                sha = (self._get(f"{url}.sha256", 15.0).decode("utf-8", "replace").split() or [""])[0].lower()
            except urllib.error.HTTPError as e:
                if e.code == 404:  # no small update from this version
                    continue
                raise
            if re.fullmatch(r"[0-9a-f]{64}", sha):
                out.update(url=url, type="installer", patch=name in small, sha256=sha, _accept="application/octet-stream")
                return out
        return out

    def _install_failed(self, latest: str, times: int, left_s: float) -> dict:
        self.state["status"] = "install_failed"
        self.state["installer_path"] = ""
        self.state["error"] = (f"{latest} was downloaded but did not install on this laptop (failed {times}x); "
                               f"next try in {max(1, round(left_s / 86400))} day(s)")
        return dict(self.state)

    def check_and_apply(self, launch_installer: bool = False) -> dict:
        """Find the latest release; verify SHA-256; apply content zip or stage/run Windows installer."""
        if not (self.manifest_url or self.github_repo):
            return dict(self.state)
        try:
            self.state["status"] = "checking"
            if self.github_repo:
                manifest = self._github_manifest()
            else:
                manifest = json.loads(self._get(self.manifest_url, 5.0).decode("utf-8"))
            latest = str(manifest.get("version") or __version__)
            self.state["latest"] = latest
            if _ver_tuple(latest) <= _ver_tuple(__version__):
                self.state["available"] = False
                self.state["status"] = "up_to_date"
                return dict(self.state)

            self.state["available"] = True
            bundle_url = str(
                manifest.get("installer_url") or manifest.get("content_url") or manifest.get("url") or ""
            ).strip()
            expected_sha = str(manifest.get("sha256") or "").strip().lower()
            if not bundle_url or not expected_sha:
                self.state["status"] = "available_manual"
                return dict(self.state)

            is_exe = manifest.get("type") == "installer" or (
                manifest.get("type") != "content" and bundle_url.lower().split("?")[0].endswith(".exe"))
            updates_dir = self.install_dir / "updates"
            exe_path = updates_dir / f"Pragati-Setup-{latest}.exe"
            if is_exe and not launch_installer:  # a teacher or IT person asking for it now is never held back
                side = exe_path.with_name(exe_path.name + ".sha256")
                if side.is_file() and not exe_path.is_file():
                    # Downloaded and verified, then gone: the antivirus took it. Do not fetch ~220 MB again every day.
                    _hold(updates_dir, latest)
                    side.unlink(missing_ok=True)
                    self.log(f"updater: {exe_path.name} was removed from this laptop (antivirus?); waiting before the next try")
                times, left = _failures(updates_dir, latest)
                if left:
                    return self._install_failed(latest, times, left)
            if is_exe and exe_path.is_file():
                cached_sha = _sha256_file(exe_path)
                if cached_sha == expected_sha:
                    self.state["installer_path"] = str(exe_path)
                    self.state["status"] = "installer_ready"
                    self.state["error"] = ""
                    if launch_installer:
                        self.launch_staged(delay_s=0.0)
                    return dict(self.state)

            self.state["status"] = "downloading"
            updates_dir.mkdir(parents=True, exist_ok=True)
            part = updates_dir / ((exe_path.name if is_exe else f"content-{latest}.zip") + ".part")
            for old in updates_dir.iterdir():
                if old.is_file() and old not in (part, exe_path, exe_path.with_name(exe_path.name + ".sha256")):
                    if old.suffix in (".tmp", ".part", ".exe", ".sha256"):
                        old.unlink(missing_ok=True)
            if shutil.disk_usage(updates_dir).free < 600_000_000:
                raise OSError("not enough free disk space (<600 MB) for update")
            self.log(f"updater: downloading {latest}" + (" (small patch)" if manifest.get("patch") else "") + (f" (continuing from {part.stat().st_size // CHUNK} MB)"
                                                         if part.is_file() else ""))
            resumed = part.is_file() and part.stat().st_size > 0
            actual_sha = self._download(bundle_url, str(manifest.get("_accept") or ""), part)
            if actual_sha != expected_sha and resumed:
                # The saved part did not fit what the server sent on (an older Pragati wrote it, or the laptop
                # was switched off mid-write): heal at once with one clean download, instead of failing this
                # run and waiting up to an hour for the next try.
                part.unlink(missing_ok=True)
                self.log("updater: continued download did not match its checksum; downloading again from the start")
                actual_sha = self._download(bundle_url, str(manifest.get("_accept") or ""), part)
            if actual_sha != expected_sha:
                part.unlink(missing_ok=True)  # corrupt: start again from zero next time
                raise ValueError(f"sha256 mismatch: expected {expected_sha}, got {actual_sha}")

            if is_exe:
                os.replace(part, exe_path)
                exe_path.with_name(exe_path.name + ".sha256").write_text(expected_sha, encoding="utf-8")
                marker = exe_path.with_name(exe_path.name + ".patch")
                if manifest.get("patch"):
                    marker.write_text("1", encoding="utf-8")
                else:
                    marker.unlink(missing_ok=True)
                self.state["installer_path"] = str(exe_path)
                self.state["status"] = "installer_ready"
                self.state["error"] = ""
                if launch_installer:
                    self.launch_staged(delay_s=0.0)
                self.log(f"updater: staged installer {exe_path.name}")
                return dict(self.state)

            with tempfile.TemporaryDirectory() as tmp:
                zip_path = Path(tmp) / "update.zip"
                shutil.move(str(part), str(zip_path))
                self._apply_zip(zip_path, Path(tmp) / "stage")

            self.state["applied"] = True
            self.state["status"] = "updated"
            self.state["error"] = ""
            self.log(f"updater: applied version {latest}")
        except Exception as e:  # noqa: BLE001 - offline or network error is expected
            self.state["status"] = "offline_or_error"
            if str(e) != self.state.get("error"):  # say each new problem once, so the log shows why
                self.log(f"updater: {type(e).__name__}: {e}")
            self.state["error"] = str(e)
        return dict(self.state)

    def _apply_zip(self, zip_path: Path, stage_dir: Path) -> None:
        """Safely extract verified zip and atomically update ui/content/ (or stage app zip)."""
        stage_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.namelist():
                target = (stage_dir / member).resolve()
                if not str(target).startswith(str(stage_dir.resolve())):
                    raise ValueError(f"unsafe zip path: {member}")
            zf.extractall(stage_dir)

        new_content = stage_dir / "content"
        if not new_content.is_dir():
            new_content = stage_dir / "ui" / "content"
        if new_content.is_dir():
            live_content = self.ui_dir / "content"
            backup = self.ui_dir / "content.bak"
            if backup.exists():
                shutil.rmtree(backup)
            if live_content.exists():
                shutil.move(str(live_content), str(backup))
            try:
                shutil.move(str(new_content), str(live_content))
            except Exception:
                if backup.exists() and not live_content.exists():
                    shutil.move(str(backup), str(live_content))
                raise
            if backup.exists():
                shutil.rmtree(backup, ignore_errors=True)
        else:
            staged_zip = self.install_dir / "pending_update.zip"
            shutil.copy2(str(zip_path), str(staged_zip))
