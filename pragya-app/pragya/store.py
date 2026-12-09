"""SQLite storage. One file on the laptop; survives a forced shutdown (WAL + FULL sync)."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import secrets
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS students(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, cls INTEGER, lang TEXT, avatar TEXT,
  experience TEXT, created_at TEXT, archived INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS progress(
  student_id TEXT, lesson_id TEXT, status TEXT, stars INTEGER DEFAULT 0,
  attempts INTEGER DEFAULT 0, updated_at TEXT, PRIMARY KEY(student_id, lesson_id));
CREATE TABLE IF NOT EXISTS attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT, lesson_id TEXT, passed INTEGER,
  stars INTEGER, detail TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT, started_at TEXT, ended_at TEXT);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT, kind TEXT, detail TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS ratings(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT, lesson_id TEXT, face INTEGER, created_at TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sync_queue(
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, payload TEXT NOT NULL,
  created_at TEXT NOT NULL, synced_at TEXT);
CREATE TABLE IF NOT EXISTS turns(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT, screen TEXT, heard TEXT,
  conf REAL DEFAULT 0.0, command TEXT, source TEXT, latency_ms INTEGER DEFAULT 0,
  confused INTEGER DEFAULT 0, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_attempts_student ON attempts(student_id);
CREATE INDEX IF NOT EXISTS ix_events_student ON events(student_id);
CREATE INDEX IF NOT EXISTS ix_sync_pending ON sync_queue(synced_at);
CREATE INDEX IF NOT EXISTS ix_turns_student ON turns(student_id);
"""

DEFAULT_TEACHER_PIN = "123456"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hash_pin(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 200_000).hex()


class Store:
    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript(SCHEMA)
        if self.get_setting("teacher_pin_hash") is None:
            self.set_teacher_pin(DEFAULT_TEACHER_PIN, must_change=True)
        if self.get_setting("laptop_id") is None:
            self.set_setting("laptop_id", "LAPTOP-" + secrets.token_hex(3).upper())
        self._pin_fails, self._pin_locked_until = 0, 0.0

    # ------------------------------------------------------------ helpers
    def _exec(self, sql: str, args=()):
        with self._lock:
            return self.db.execute(sql, args)

    def _all(self, sql: str, args=()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def get_setting(self, key: str):
        rows = self._all("SELECT value FROM settings WHERE key=?", (key,))
        return rows[0]["value"] if rows else None

    def set_setting(self, key: str, value: str) -> None:
        self._exec("INSERT INTO settings(key,value) VALUES(?,?) "
                   "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))

    # ------------------------------------------------------------ students
    def students(self) -> list[dict]:
        return self._all("SELECT * FROM students WHERE archived=0 ORDER BY created_at")

    def student(self, sid: str) -> dict | None:
        rows = self._all("SELECT * FROM students WHERE id=?", (sid,))
        return rows[0] if rows else None

    def create_student(self, name: str, cls: int, lang: str, avatar: str, experience: str) -> dict:
        name = (name or "").strip()[:30]
        if not name:
            raise ValueError("name required")
        sid = uuid.uuid4().hex[:12]
        safe_lang = lang if lang in ("en", "hi") else "hi"
        safe_exp = experience or "never"
        self._exec("INSERT INTO students(id,name,cls,lang,avatar,experience,created_at) VALUES(?,?,?,?,?,?,?)",
                   (sid, name, int(cls or 0), safe_lang, avatar or "🦁", safe_exp, now()))
        self.enqueue_sync("student_profile", {
            "student_id": sid, "cls": int(cls or 0), "lang": safe_lang, "experience": safe_exp,
        })
        return self.student(sid)

    def update_student(self, sid: str, **fields) -> dict | None:
        allowed = {k: v for k, v in fields.items() if k in {"name", "cls", "lang", "avatar", "experience", "archived"}}
        for k, v in allowed.items():
            self._exec(f"UPDATE students SET {k}=? WHERE id=?", (v, sid))
        return self.student(sid)

    # ------------------------------------------------------------ progress
    def progress(self, sid: str) -> dict:
        return {r["lesson_id"]: r for r in self._all("SELECT * FROM progress WHERE student_id=?", (sid,))}

    def record_attempt(self, sid: str, lesson_id: str, passed: bool, stars: int, detail: dict | None = None) -> dict:
        stars = max(0, min(int(stars or 0), 3))
        self._exec("INSERT INTO attempts(student_id,lesson_id,passed,stars,detail,created_at) VALUES(?,?,?,?,?,?)",
                   (sid, lesson_id, int(bool(passed)), stars, json.dumps(detail or {}, ensure_ascii=False), now()))
        cur = self.progress(sid).get(lesson_id)
        status = "done" if passed or (cur and cur["status"] == "done") else "tried"
        best = max(stars if passed else 0, cur["stars"] if cur else 0)
        self._exec("INSERT INTO progress(student_id,lesson_id,status,stars,attempts,updated_at) VALUES(?,?,?,?,1,?) "
                   "ON CONFLICT(student_id,lesson_id) DO UPDATE SET status=?, stars=?, attempts=attempts+1, updated_at=?",
                   (sid, lesson_id, status, best, now(), status, best, now()))
        self.enqueue_sync("attempt", {"student_id": sid, "lesson_id": lesson_id, "passed": bool(passed), "stars": int(stars)})
        return self.progress(sid)[lesson_id]

    def attempts(self, sid: str) -> list[dict]:
        return self._all("SELECT * FROM attempts WHERE student_id=? ORDER BY id", (sid,))

    # ------------------------------------------------------------ sessions, events, ratings
    def start_session(self, sid: str) -> int:
        rid = self._exec("INSERT INTO sessions(student_id,started_at) VALUES(?,?)", (sid, now())).lastrowid
        self.enqueue_sync("session", {"session_id": rid, "student_id": sid, "action": "start"})
        return rid

    def end_session(self, session_id: int) -> None:
        ended = now()
        self._exec("UPDATE sessions SET ended_at=? WHERE id=?", (ended, session_id))
        rows = self._all("SELECT student_id, started_at FROM sessions WHERE id=?", (session_id,))
        if rows:
            dur_s = 0
            try:
                t0 = datetime.fromisoformat(rows[0]["started_at"])
                t1 = datetime.fromisoformat(ended)
                dur_s = max(0, int((t1 - t0).total_seconds()))
            except Exception:
                dur_s = 0
            self.enqueue_sync("session", {
                "session_id": session_id, "student_id": rows[0]["student_id"],
                "action": "end", "duration_s": dur_s,
            })

    def log(self, sid: str | None, kind: str, detail: dict | str | None = None) -> None:
        d = detail if isinstance(detail, str) else json.dumps(detail or {}, ensure_ascii=False)
        self._exec("INSERT INTO events(student_id,kind,detail,created_at) VALUES(?,?,?,?)", (sid, kind, d[:500], now()))

    def log_turn(
        self,
        sid: str | None,
        screen: str,
        heard: str,
        conf: float = 0.0,
        command: str = "",
        source: str = "none",
        latency_ms: int = 0,
        confused: bool = False,
    ) -> int:
        rid = self._exec(
            "INSERT INTO turns(student_id,screen,heard,conf,command,source,latency_ms,confused,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (sid, screen[:30], (heard or "")[:200], round(float(conf), 2), command[:40], source[:20],
             int(latency_ms), 1 if confused else 0, now()),
        ).lastrowid
        self.enqueue_sync("turn", {
            "student_id": sid, "screen": screen[:30], "conf": round(float(conf), 2),
            "command": command[:40], "source": source[:20], "latency_ms": int(latency_ms),
            "confused": bool(confused),
        })
        return rid

    def turn_summary(self) -> dict:
        total = self._all("SELECT COUNT(*) AS n FROM turns")[0]["n"]
        by_src = {r["source"]: r["n"] for r in self._all("SELECT source, COUNT(*) AS n FROM turns GROUP BY source")}
        confused = self._all("SELECT COUNT(*) AS n FROM turns WHERE confused=1")[0]["n"]
        return {"total": total, "by_source": by_src, "confused": confused}

    def rate(self, sid: str, lesson_id: str, face: int) -> None:
        self._exec("INSERT INTO ratings(student_id,lesson_id,face,created_at) VALUES(?,?,?,?)",
                   (sid, lesson_id, int(face), now()))
        self.enqueue_sync("rating", {"student_id": sid, "lesson_id": lesson_id, "face": int(face)})

    # ------------------------------------------------------------ offline sync queue
    def enqueue_sync(self, kind: str, payload: dict) -> int:
        return self._exec(
            "INSERT INTO sync_queue(kind,payload,created_at) VALUES(?,?,?)",
            (kind, json.dumps(payload or {}, ensure_ascii=False), now()),
        ).lastrowid

    def pending_sync(self, limit: int = 50) -> list[dict]:
        rows = self._all("SELECT id, kind, payload, created_at FROM sync_queue WHERE synced_at IS NULL ORDER BY id LIMIT ?", (int(limit),))
        for r in rows:
            try:
                r["payload"] = json.loads(r["payload"])
            except json.JSONDecodeError:
                pass
        return rows

    def mark_synced(self, ids: list[int]) -> None:
        if not ids:
            return
        ph = ",".join("?" for _ in ids)
        self._exec(f"UPDATE sync_queue SET synced_at=? WHERE id IN ({ph})", (now(), *ids))

    def sync_stats(self) -> dict:
        p = self._all("SELECT COUNT(*) AS n FROM sync_queue WHERE synced_at IS NULL")[0]["n"]
        s = self._all("SELECT COUNT(*) AS n FROM sync_queue WHERE synced_at IS NOT NULL")[0]["n"]
        last = self._all("SELECT MAX(synced_at) AS ts FROM sync_queue")[0]["ts"]
        return {"pending": p, "synced": s, "last_synced_at": last}

    # ------------------------------------------------------------ teacher
    def set_teacher_pin(self, pin: str, must_change: bool = False) -> None:
        if not (pin.isdigit() and len(pin) == 6):
            raise ValueError("PIN must be 6 digits")
        salt = secrets.token_hex(8)
        self.set_setting("teacher_pin_salt", salt)
        self.set_setting("teacher_pin_hash", _hash_pin(pin, salt))
        self.set_setting("teacher_pin_must_change", "1" if must_change else "0")

    def check_teacher_pin(self, pin: str) -> dict:
        if time.time() < self._pin_locked_until:
            return {"ok": False, "locked": int(self._pin_locked_until - time.time())}
        ok = _hash_pin(str(pin), self.get_setting("teacher_pin_salt")) == self.get_setting("teacher_pin_hash")
        if ok:
            self._pin_fails = 0
            return {"ok": True, "must_change": self.get_setting("teacher_pin_must_change") == "1"}
        self._pin_fails += 1
        if self._pin_fails >= 5:
            self._pin_locked_until, self._pin_fails = time.time() + 60, 0
        return {"ok": False}

    def overview(self, lesson_count: int) -> dict:
        rows = []
        week_ago = datetime.now(timezone.utc) - timedelta(days=7)
        for s in self.students():
            prog = self.progress(s["id"])
            att = self.attempts(s["id"])
            sess = self._all("SELECT started_at FROM sessions WHERE student_id=?", (s["id"],))
            last = max([a["created_at"] for a in att] + [x["started_at"] for x in sess] + [s["created_at"]])
            done = [p for p in prog.values() if p["status"] == "done"]
            stuck = [lid for lid, p in prog.items() if p["status"] != "done" and p["attempts"] >= 3]
            inactive = datetime.fromisoformat(last) < week_ago
            rows.append({
                "id": s["id"], "name": s["name"], "cls": s["cls"], "avatar": s["avatar"], "lang": s["lang"],
                "lessons_done": len(done), "lessons_total": lesson_count,
                "stars": sum(p["stars"] for p in done), "sessions": len(sess), "last_active": last[:10],
                "flag": "inactive" if inactive else ("stuck:" + stuck[0] if stuck else ""),
            })
        ratings = self._all("SELECT face FROM ratings")
        easy = round(100 * sum(r["face"] == 3 for r in ratings) / len(ratings)) if ratings else None
        voice = self._all("SELECT COUNT(*) n FROM events WHERE kind='voice_command'")[0]["n"]
        return {"students": rows, "rated_easy_pct": easy, "voice_commands": voice,
                "laptop_id": self.get_setting("laptop_id"),
                "sessions": self._all("SELECT COUNT(*) n FROM sessions")[0]["n"]}

    def export_csv(self, lesson_ids: list[str]) -> str:
        """One row per student, one column per lesson (stars, or 'tried'). Excel-friendly."""
        buf = io.StringIO()
        w = csv.writer(buf)
        ov = self.overview(len(lesson_ids))
        w.writerow(["laptop_id", "student", "class", "language", "lessons_done", "stars", "sessions",
                    "last_active", "flag"] + lesson_ids)
        for r in ov["students"]:
            prog = self.progress(r["id"])
            cells = [(str(prog[l]["stars"]) if prog[l]["status"] == "done" else "tried") if l in prog else ""
                     for l in lesson_ids]
            w.writerow([ov["laptop_id"], r["name"], r["cls"], r["lang"], r["lessons_done"], r["stars"],
                        r["sessions"], r["last_active"], r["flag"]] + cells)
        return buf.getvalue()


def open_store(data_dir) -> Store:
    os.makedirs(data_dir, exist_ok=True)
    return Store(os.path.join(data_dir, "pragya.db"))
