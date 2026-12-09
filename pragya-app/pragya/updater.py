"""
Production auto-updater: checks a remote release manifest when online, verifies SHA-256,
and atomically applies content-pack updates (or stages binary updates).

Completely silent and non-blocking when the laptop is offline.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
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
        self._stop = threading.Event()
        self.state = {
            "configured": bool(self.manifest_url),
            "current": __version__,
            "latest": __version__,
            "available": False,
            "applied": False,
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

    def check_and_apply(self) -> dict:
        """Check manifest URL; if newer version exists and SHA-256 matches, apply content update."""
        if not self.manifest_url:
            return dict(self.state)
        try:
            self.state["status"] = "checking"
            with urllib.request.urlopen(self.manifest_url, timeout=5.0) as r:
                manifest = json.loads(r.read().decode("utf-8"))
            latest = str(manifest.get("version") or __version__)
            self.state["latest"] = latest
            if _ver_tuple(latest) <= _ver_tuple(__version__):
                self.state["available"] = False
                self.state["status"] = "up_to_date"
                return dict(self.state)

            self.state["available"] = True
            bundle_url = str(manifest.get("content_url") or manifest.get("url") or "").strip()
            expected_sha = str(manifest.get("sha256") or "").strip().lower()
            if not bundle_url or not expected_sha:
                self.state["status"] = "available_manual"
                return dict(self.state)

            self.state["status"] = "downloading"
            with tempfile.TemporaryDirectory() as tmp:
                zip_path = Path(tmp) / "update.zip"
                with urllib.request.urlopen(bundle_url, timeout=30.0) as br:
                    data = br.read()
                actual_sha = hashlib.sha256(data).hexdigest().lower()
                if actual_sha != expected_sha:
                    raise ValueError(f"sha256 mismatch: expected {expected_sha}, got {actual_sha}")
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
            # Binary/full-app update staged for next restart
            staged_zip = self.install_dir / "pending_update.zip"
            shutil.copy2(str(zip_path), str(staged_zip))
