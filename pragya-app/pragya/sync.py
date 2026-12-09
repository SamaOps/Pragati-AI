"""
Offline-first data sync: queues anonymized progress locally in SQLite and uploads
batches to a lightweight backend whenever the laptop comes online.

Never sends raw audio or personal names/PII — only laptop_id, student_id, lesson_id,
scores, and timestamps. Safe when completely offline (zero blocking, zero errors).
"""
from __future__ import annotations

import json
import os
import threading
import urllib.request
from typing import Callable

from . import __version__
from .store import Store


class SyncManager:
    def __init__(self, store: Store, config: dict | None = None, log: Callable[[str], None] = print):
        self.store = store
        self.cfg = config or {}
        self.log = log
        self.url = (os.environ.get("PRAGYA_SYNC_URL") or self.cfg.get("sync_url") or "").strip()
        self.token = (os.environ.get("PRAGYA_SYNC_TOKEN") or self.cfg.get("sync_token") or "").strip()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._last_error = ""

    def start(self, interval_seconds: float = 300.0) -> None:
        if not self.url:
            self.log("sync: offline-only mode (no sync_url configured)")
            return

        def loop():
            # Initial gentle wait so startup stays fast
            if self._stop.wait(10.0):
                return
            while not self._stop.is_set():
                self.sync_once()
                if self._stop.wait(interval_seconds):
                    break

        threading.Thread(target=loop, name="sync", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def status(self) -> dict:
        st = self.store.sync_stats()
        st["configured"] = bool(self.url)
        st["last_error"] = self._last_error
        return st

    def sync_once(self, batch_size: int = 50) -> dict:
        """Attempt one batch upload. Safe to call offline; returns {'ok', 'uploaded', 'pending'}."""
        if not self.url:
            return {"ok": False, "uploaded": 0, "reason": "not configured", **self.store.sync_stats()}
        with self._lock:
            batch = self.store.pending_sync(limit=batch_size)
            if not batch:
                return {"ok": True, "uploaded": 0, **self.store.sync_stats()}
            payload = {
                "laptop_id": self.store.get_setting("laptop_id"),
                "school": self.store.get_setting("school_name") or "",
                "app_version": __version__,
                "events": batch,
            }
            headers = {"Content-Type": "application/json"}
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            req = urllib.request.Request(self.url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    if 200 <= resp.status < 300:
                        self.store.mark_synced([int(item["id"]) for item in batch])
                        self._last_error = ""
                        self.log(f"sync: uploaded {len(batch)} events")
                        return {"ok": True, "uploaded": len(batch), **self.store.sync_stats()}
                    self._last_error = f"HTTP {resp.status}"
            except Exception as e:  # noqa: BLE001 - expected when laptop is offline
                self._last_error = str(e)
            return {"ok": False, "uploaded": 0, "error": self._last_error, **self.store.sync_stats()}
