"""
Offline-first data sync: queues pseudonymous progress locally in SQLite and uploads
batches to a lightweight backend whenever the laptop comes online.

Uploads include stable student IDs and learning-use details, but not student names or raw audio.
The one piece of text sent is a question the answer bank could not answer (child's name and numbers removed,
no student id), so the team can approve an answer that every laptop then downloads (answers.py). Records remain queued until the laptop is assigned
to a school and sync is configured.
"""
from __future__ import annotations

import json
import os
import socket
import threading
import time
import urllib.parse
import urllib.request
from typing import Callable

from . import __version__
from .store import Store, now


UPLOAD_TIMEOUT_S = 60.0
ANSWERS_EVERY_S = 1800.0  # look for newly approved answers at most every 30 minutes
SYLLABUS_EVERY_S = 6 * 3600.0  # the syllabus changes rarely
OFFLINE_RETRY_S = 60.0  # records waiting and no internet: look again every minute, so they go up soon after it is back

class SyncManager:
    def __init__(self, store: Store, config: dict | None = None, log: Callable[[str], None] = print,
                 update_state: Callable[[], dict] | None = None, answers=None, syllabus=None,
                 on_syllabus: Callable[[], None] | None = None, on_online: Callable[[dict], None] | None = None):
        self.store = store
        self.answers = answers  # answers.ApprovedAnswers: the team's approved answers, downloaded here
        self._answers_at = 0.0
        self.syllabus = syllabus  # syllabus.Syllabus: a newer computer syllabus is downloaded here
        self._on_syllabus = on_syllabus
        self._on_online = on_online
        self._syllabus_at = 0.0
        self.cfg = config or {}
        self.log = log
        self._update_state = update_state
        self.url = (os.environ.get("PRAGYA_SYNC_URL") or self.cfg.get("sync_url") or "").strip()
        self.token = (os.environ.get("PRAGYA_SYNC_TOKEN") or self.cfg.get("sync_token") or "").strip()
        self._stop = threading.Event()
        self._wake = threading.Event()  # kick(): send now instead of at the next 5-minute round
        self._lock = threading.Lock()
        self._last_error = ""
        self._offline = False  # the last upload failed because this laptop has no internet

    def headers(self) -> dict:
        """Who this laptop is: the shared token, and its own key (older servers ignore the key)."""
        h = {"X-Laptop-Id": self.store.get_setting("laptop_id"), "X-Laptop-Key": self.store.laptop_key()}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def start(self, interval_seconds: float = 300.0) -> None:
        if not self.url:
            self.log("sync: offline-only mode (no sync_url configured)")
            return

        def loop():
            # Initial gentle wait so startup stays fast
            self._wake.wait(10.0)
            while not self._stop.is_set():
                self._wake.clear()
                try:
                    self.sync_all()
                    self.fetch_answers()
                    self.fetch_syllabus()
                except Exception as e:  # noqa: BLE001
                    if "closed" in str(e).lower():  # the app is closing: its database is shut, nothing left to send
                        return
                    self.log(f"sync: round skipped ({type(e).__name__})")
                self._wake.wait(min(interval_seconds, OFFLINE_RETRY_S) if self._offline else interval_seconds)

        threading.Thread(target=loop, name="sync", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def kick(self) -> None:
        """Send what is waiting now. Used right after the school is chosen and a child is added: at a setup
        day the team often closes the laptop within minutes, before the 5-minute round comes."""
        self._wake.set()

    def flush(self, wait_s: float = 8.0) -> None:
        """At close: one last try to send what is waiting, for at most `wait_s` seconds. Offline this ends at once;
        a cut-off upload is sent again next time (the server keeps each record once)."""
        if not self.url or self.store.get_setting("school_setup_done") != "1" or not self.store.sync_stats().get("pending"):
            return
        t = threading.Thread(target=self.sync_all, kwargs={"max_batches": 20}, name="sync-flush", daemon=True)
        t.start()
        t.join(wait_s)

    def status(self) -> dict:
        st = self.store.sync_stats()
        st["configured"] = bool(self.url)
        st["school_registered"] = self.store.get_setting("school_setup_done") == "1"  # nothing is sent before this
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

    def fetch_answers(self, force: bool = False) -> dict:
        """Download the answers the team approved (GET <server>/answers). Only when something changed.
        Offline, or an older server without /answers: nothing happens, the saved copy keeps working."""
        if self.answers is None or not self.url or (not force and time.monotonic() - self._answers_at < ANSWERS_EVERY_S):
            return {"ok": False}
        self._answers_at = time.monotonic()
        base = self.url.rstrip("/")
        base = base[: -len("/sync")] if base.endswith("/sync") else base
        url = f"{base}/answers?" + urllib.parse.urlencode({"since": self.answers.version or ""})
        req = urllib.request.Request(url, headers=self.headers())
        try:
            with urllib.request.urlopen(req, timeout=UPLOAD_TIMEOUT_S) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001 - offline or old server
            return {"ok": False, "error": f"{type(e).__name__}"}
        if not isinstance(data, dict) or data.get("unchanged") or not isinstance(data.get("items"), list):
            return {"ok": True, "changed": False}
        n = self.answers.save({"version": str(data.get("version") or ""), "items": data["items"]})
        self.log(f"sync: {n} approved answers from the team")
        return {"ok": True, "changed": True, "count": n}

    def fetch_syllabus(self, force: bool = False) -> dict:
        """Download a newer computer syllabus (GET <server>/syllabus). Offline, an older server, or a broken file:
        nothing happens and the laptop keeps the syllabus it has."""
        if self.syllabus is None or not self.url or (not force and self._syllabus_at and
                                                     time.monotonic() - self._syllabus_at < SYLLABUS_EVERY_S):
            return {"ok": False}
        self._syllabus_at = time.monotonic()
        base = self.url.rstrip("/")
        base = base[: -len("/sync")] if base.endswith("/sync") else base
        url = f"{base}/syllabus?" + urllib.parse.urlencode({"since": self.syllabus.version})
        req = urllib.request.Request(url, headers=self.headers())
        try:
            with urllib.request.urlopen(req, timeout=UPLOAD_TIMEOUT_S) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if not isinstance(data, dict) or data.get("unchanged"):
                return {"ok": True, "changed": False}
            changed = self.syllabus.save(data)
        except Exception as e:  # noqa: BLE001 - offline, old server, or the disk is full
            self._syllabus_at = 0.0  # try again at the next round
            return {"ok": False, "error": f"{type(e).__name__}"}
        if changed:
            self.log(f"sync: computer syllabus {self.syllabus.version}")
            if self._on_syllabus:
                self._on_syllabus()
        return {"ok": True, "changed": changed}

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
                "sent_at": now(),  # the laptop's clock: lets the server spot a laptop whose date is wrong
                "update_status": self._update_state() if self._update_state else {},
                "events": batch,
            }
            headers = {"Content-Type": "application/json", **self.headers()}
            req = urllib.request.Request(self.url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
            error, self._offline = "", False
            try:
                # 60 s: the free Render server sleeps when unused and takes 30-50 s to wake up.
                with urllib.request.urlopen(req, timeout=UPLOAD_TIMEOUT_S) as resp:
                    if 200 <= resp.status < 300:
                        raw = resp.read().decode("utf-8", "replace") if hasattr(resp, "read") else ""
                        self.store.mark_synced([int(item["id"]) for item in batch])
                        if self._last_error:
                            self.log("sync: working again")
                        self._last_error = ""
                        self.log(f"sync: uploaded {len(batch)} events")
                        try:
                            info = json.loads(raw) if raw.strip() else {}
                        except ValueError:
                            info = {}
                        info = info if isinstance(info, dict) else {}
                        if "day_lock" in (info.get("accepts") or []):
                            self.store.resend_day_targets()
                        if self._on_online:
                            self._on_online(info)
                        return {"ok": True, "uploaded": len(batch), **self.store.sync_stats()}
                    error = f"HTTP {resp.status}"
            except Exception as e:  # noqa: BLE001 - expected when laptop is offline
                error = f"{type(e).__name__}: {e}"
                self._offline = isinstance(getattr(e, "reason", None), socket.gaierror)  # no internet: the address is not found
            if error != self._last_error:  # log each new problem once, not every 5 minutes
                self.log(f"sync: upload failed ({error}); {self.store.sync_stats()['pending']} waiting, will retry")
            self._last_error = error
            return {"ok": False, "uploaded": 0, "error": self._last_error, **self.store.sync_stats()}
