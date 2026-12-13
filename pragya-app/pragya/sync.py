"""
Offline-first data sync: queues pseudonymous progress locally in SQLite and uploads
batches to a lightweight backend whenever the laptop comes online.

Uploads include stable student IDs and learning-use details, but not student names,
raw audio, or speech transcripts. Records remain queued until the laptop is assigned
to a school and sync is configured.
"""
from __future__ import annotations

import json
import os
import threading
import urllib.request
from typing import Callable

from . import __version__
from .store import Store


UPLOAD_TIMEOUT_S = 60.0

class SyncManager:
    def __init__(self, store: Store, config: dict | None = None, log: Callable[[str], None] = print,
                 update_state: Callable[[], dict] | None = None):
        self.store = store
        self.cfg = config or {}
        self.log = log
        self._update_state = update_state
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
                self.sync_all()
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

    def sync_all(self, max_batches: int = 200) -> dict:
        """Upload everything waiting, batch after batch, so a laptop that was offline for weeks
        catches up the first time it is online (not 50 records every 5 minutes)."""
        total, res = 0, {}
        for _ in range(max_batches):
            res = self.sync_once()
            total += res.get("uploaded", 0)
            if not res.get("ok") or not res.get("uploaded") or self._stop.is_set():
                break
        return {**res, "uploaded": total}

    def sync_once(self, batch_size: int = 50) -> dict:
        """Attempt one batch upload. Safe to call offline; returns {'ok', 'uploaded', 'pending'}."""
        if not self.url:
            return {"ok": False, "uploaded": 0, "reason": "not configured", **self.store.sync_stats()}
        if self.store.get_setting("school_setup_done") != "1":
            return {"ok": False, "uploaded": 0, "reason": "school not registered", **self.store.sync_stats()}
        with self._lock:
            batch = self.store.pending_sync(limit=batch_size)
            if not batch:
                return {"ok": True, "uploaded": 0, **self.store.sync_stats()}
            school = self.store.current_school() or {}
            device = self.store.device() or {}
            payload = {
                "laptop_id": self.store.get_setting("laptop_id"),
                # flat fields kept for older backends
                "school": school.get("name", ""),
                "udise": school.get("udise", ""),
                "school_id": school.get("school_id", "") or "",
                "city": school.get("city", "") or "",
                "district": school.get("district", "") or "",
                "state": school.get("state", "") or "",
                "partner_name": school.get("partner_name", "") or "",
                "school_details": {k: school.get(k) for k in self.store.SCHOOL_COLS if k in school},
                "device": {k: device.get(k) for k in ("serial_number", "mac_address", "manufacturer", "model", "ram_gb")},
                "app_version": __version__,
                "update_status": self._update_state() if self._update_state else {},
                "events": batch,
            }
            headers = {"Content-Type": "application/json"}
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            req = urllib.request.Request(self.url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
            error = ""
            try:
                # 60 s: the free Render server sleeps when unused and takes 30-50 s to wake up.
                with urllib.request.urlopen(req, timeout=UPLOAD_TIMEOUT_S) as resp:
                    if 200 <= resp.status < 300:
                        self.store.mark_synced([int(item["id"]) for item in batch])
                        if self._last_error:
                            self.log("sync: working again")
                        self._last_error = ""
                        self.log(f"sync: uploaded {len(batch)} events")
                        return {"ok": True, "uploaded": len(batch), **self.store.sync_stats()}
                    error = f"HTTP {resp.status}"
            except Exception as e:  # noqa: BLE001 - expected when laptop is offline
                error = f"{type(e).__name__}: {e}"
            if error != self._last_error:  # log each new problem once, not every 5 minutes
                self.log(f"sync: upload failed ({error}); {self.store.sync_stats()['pending']} waiting, will retry")
            self._last_error = error
            return {"ok": False, "uploaded": 0, "error": self._last_error, **self.store.sync_stats()}
