"""
Production auto-updater: checks a remote release manifest when online, verifies SHA-256,
and atomically applies content-pack updates or stages/launches a Windows installer (.exe).

Completely silent and non-blocking when the laptop is offline.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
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


class AutoUpdater:
    def __init__(self, install_dir: Path, ui_dir: Path, config: dict | None = None, log: Callable[[str], None] = print):
        self.install_dir = Path(install_dir)
        self.ui_dir = Path(ui_dir)
        self.cfg = config or {}
        self.log = log
        self.manifest_url = (os.environ.get("PRAGYA_UPDATE_URL") or self.cfg.get("update_manifest_url") or "").strip()
        self.token = (os.environ.get("PRAGYA_UPDATE_TOKEN") or self.cfg.get("update_token") or "").strip()
        self._stop = threading.Event()
        self.state = {
            "configured": bool(self.manifest_url),
            "current": __version__,
            "latest": __version__,
            "available": False,
            "applied": False,
            "installer_path": "",
            "status": "idle",
            "error": "",
        }

    def start(self) -> None:
        if not self.manifest_url:
            self.log("updater: disabled (no update_manifest_url configured)")
            return

        def run():
            if self._stop.wait(15.0):
                return
            self.check_and_apply()

        threading.Thread(target=run, name="updater", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def launch_staged(self, delay_s: float = 2.0) -> bool:
        """Launch a verified staged Windows installer silently (called on app exit or teacher trigger)."""
        exe_str = str(self.state.get("installer_path") or "")
        if os.name != "nt" or self.state.get("status") != "installer_ready" or not os.path.isfile(exe_str):
            return False
        flags = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /FORCECLOSEAPPLICATIONS"
        wait = max(0, int(delay_s))
        if wait > 0:
            cmd = ["cmd", "/c", f'timeout /t {wait} /nobreak >nul && "{exe_str}" {flags}']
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

    def _request(self, url: str) -> urllib.request.Request:
        headers = {"User-Agent": f"PragatiAI/{__version__}"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return urllib.request.Request(url, headers=headers)

    def check_and_apply(self, launch_installer: bool = False) -> dict:
        """Check manifest URL; verify SHA-256; apply content zip or stage/run Windows installer."""
        if not self.manifest_url:
            return dict(self.state)
        try:
            self.state["status"] = "checking"
            with urllib.request.urlopen(self._request(self.manifest_url), timeout=5.0) as r:
                manifest = json.loads(r.read().decode("utf-8"))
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

            is_exe = bundle_url.lower().split("?")[0].endswith(".exe") or manifest.get("type") == "installer"
            updates_dir = self.install_dir / "updates"
            exe_path = updates_dir / f"Pragati-Setup-{latest}.exe"
            if is_exe and exe_path.is_file():
                cached_sha = hashlib.sha256(exe_path.read_bytes()).hexdigest().lower()
                if cached_sha == expected_sha:
                    self.state["installer_path"] = str(exe_path)
                    self.state["status"] = "installer_ready"
                    self.state["error"] = ""
                    if launch_installer:
                        self.launch_staged(delay_s=0.0)
                    return dict(self.state)

            self.state["status"] = "downloading"
            with urllib.request.urlopen(self._request(bundle_url), timeout=60.0) as br:
                data = br.read()
            actual_sha = hashlib.sha256(data).hexdigest().lower()
            if actual_sha != expected_sha:
                raise ValueError(f"sha256 mismatch: expected {expected_sha}, got {actual_sha}")

            if is_exe:
                updates_dir.mkdir(parents=True, exist_ok=True)
                tmp_exe = exe_path.with_suffix(".tmp")
                tmp_exe.write_bytes(data)
                os.replace(tmp_exe, exe_path)
                self.state["installer_path"] = str(exe_path)
                self.state["status"] = "installer_ready"
                self.state["error"] = ""
                if launch_installer:
                    self.launch_staged(delay_s=0.0)
                self.log(f"updater: staged installer {exe_path.name}")
                return dict(self.state)

            with tempfile.TemporaryDirectory() as tmp:
                zip_path = Path(tmp) / "update.zip"
                zip_path.write_bytes(data)
                self._apply_zip(zip_path, Path(tmp) / "stage")

            self.state["applied"] = True
            self.state["status"] = "updated"
            self.state["error"] = ""
            self.log(f"updater: applied version {latest}")
        except Exception as e:  # noqa: BLE001 - offline or network error is expected
            self.state["status"] = "offline_or_error"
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
