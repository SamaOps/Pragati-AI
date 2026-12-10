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
CREATE TABLE IF NOT EXISTS schools_cache(
  udise TEXT PRIMARY KEY, school_id TEXT, name TEXT NOT NULL, school_type_id INTEGER, school_type TEXT,
  city TEXT, district TEXT, district_code TEXT, state TEXT, zipcode TEXT, country TEXT DEFAULT 'IN',
  ngo_id TEXT, partner_name TEXT, distribution_host_id TEXT, status TEXT, udise_fixed INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS device(
  laptop_id TEXT PRIMARY KEY, serial_number TEXT, mac_address TEXT, manufacturer TEXT, model TEXT,
  ram_gb REAL, detected_at TEXT);
CREATE TABLE IF NOT EXISTS school_assignment(
  id INTEGER PRIMARY KEY AUTOINCREMENT, udise TEXT NOT NULL, school_json TEXT NOT NULL,
  assigned_at TEXT NOT NULL, assigned_by TEXT NOT NULL, ended_at TEXT);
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
        self._migrate()
        if self.get_setting("teacher_pin_hash") is None:
            self.set_teacher_pin(DEFAULT_TEACHER_PIN, must_change=True)
        if self.get_setting("laptop_id") is None:
            self.set_setting("laptop_id", "LAPTOP-" + secrets.token_hex(3).upper())
        self._pin_fails, self._pin_locked_until = 0, 0.0
        self.sync_names = False  # send student names to the backend? set from pragya.config.json "sync_student_names"
        self.close_open_sessions()  # the app was closed or crashed while a child was learning
        self.queue_history()        # once per laptop: everything learned so far, in today's upload format
        self._prune()

    def _prune(self) -> None:
        """Keep the laptop's database small: drop uploaded queue rows and old debug logs."""
        month = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds")
        quarter = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat(timespec="seconds")
        self._exec("DELETE FROM sync_queue WHERE synced_at IS NOT NULL AND synced_at < ?", (month,))
        self._exec("DELETE FROM events WHERE created_at < ?", (quarter,))
        self._exec("DELETE FROM turns WHERE created_at < ?", (quarter,))

    def _migrate(self) -> None:
        """Add columns that older pragya.db files do not have (SQLite has no ADD COLUMN IF NOT EXISTS)."""
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(students)").fetchall()}
        if "school_udise" not in cols:
            self.db.execute("ALTER TABLE students ADD COLUMN school_udise TEXT NOT NULL DEFAULT ''")
        self.db.execute("CREATE INDEX IF NOT EXISTS ix_students_school ON students(school_udise)")
        if "last_active_at" not in {r[1] for r in self.db.execute("PRAGMA table_info(sessions)").fetchall()}:
            self.db.execute("ALTER TABLE sessions ADD COLUMN last_active_at TEXT")
        self.db.execute("UPDATE turns SET heard='' WHERE heard IS NOT NULL AND heard<>''")  # never keep what children said
        # Students made before the laptop had a school (or by an older version) belong to its school.
        udise = self.get_setting("school_udise") or ""
        if udise and self.get_setting("school_setup_done") == "1":
            self.db.execute("UPDATE students SET school_udise=? WHERE school_udise=''", (udise,))

    def school_udise(self) -> str:
        """UDISE of the laptop's current school ('' when it has none yet)."""
        return (self.get_setting("school_udise") or "") if self.get_setting("school_setup_done") == "1" else ""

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
    def students(self, all_schools: bool = False) -> list[dict]:
        """Students of the laptop's current school (a moved laptop does not show the old school's children)."""
        if all_schools:
            return self._all("SELECT * FROM students WHERE archived=0 ORDER BY created_at")
        return self._all("SELECT * FROM students WHERE archived=0 AND school_udise=? ORDER BY created_at",
                         (self.school_udise(),))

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
        self._exec("INSERT INTO students(id,name,cls,lang,avatar,experience,created_at,school_udise) "
                   "VALUES(?,?,?,?,?,?,?,?)",
                   (sid, name, int(cls or 0), safe_lang, avatar or "🦁", safe_exp, now(), self.school_udise()))
        self._sync_profile(sid)
        return self.student(sid)

    def _sync_profile(self, sid: str) -> None:
        """What the backend keeps about a child. The name only when the school allowed it."""
        st = self.student(sid)
        if not st:
            return
        payload = {"student_id": sid, "udise": st.get("school_udise") or "", "avatar": st.get("avatar") or "",
                   "cls": int(st.get("cls") or 0), "lang": st.get("lang") or "", "experience": st.get("experience") or "",
                   "created_at": st.get("created_at"), "archived": bool(st.get("archived"))}
        if self.sync_names:
            payload["name"] = st.get("name") or ""
        self.enqueue_sync("student_profile", payload)

    def update_student(self, sid: str, **fields) -> dict | None:
        allowed = {k: v for k, v in fields.items() if k in {"name", "cls", "lang", "avatar", "experience", "archived"}}
        for k, v in allowed.items():
            self._exec(f"UPDATE students SET {k}=? WHERE id=?", (v, sid))
        if allowed:
            self._sync_profile(sid)
        return self.student(sid)

    # ------------------------------------------------------------ progress
    def progress(self, sid: str) -> dict:
        return {r["lesson_id"]: r for r in self._all("SELECT * FROM progress WHERE student_id=?", (sid,))}

    def record_attempt(self, sid: str, lesson_id: str, passed: bool, stars: int, detail: dict | None = None) -> dict:
        stars = max(0, min(int(stars or 0), 3))
        t = now()
        aid = self._exec("INSERT INTO attempts(student_id,lesson_id,passed,stars,detail,created_at) VALUES(?,?,?,?,?,?)",
                         (sid, lesson_id, int(bool(passed)), stars, json.dumps(detail or {}, ensure_ascii=False), t)).lastrowid
        self.touch(sid)
        cur = self.progress(sid).get(lesson_id)
        status = "done" if passed or (cur and cur["status"] == "done") else "tried"
        best = max(stars if passed else 0, cur["stars"] if cur else 0)
        self._exec("INSERT INTO progress(student_id,lesson_id,status,stars,attempts,updated_at) VALUES(?,?,?,?,1,?) "
                   "ON CONFLICT(student_id,lesson_id) DO UPDATE SET status=?, stars=?, attempts=attempts+1, updated_at=?",
                   (sid, lesson_id, status, best, now(), status, best, now()))
        self.enqueue_sync("attempt", self._attempt_payload(self._all("SELECT * FROM attempts WHERE id=?", (aid,))[0]))
        return self.progress(sid)[lesson_id]

    @staticmethod
    def _attempt_payload(r: dict) -> dict:
        try:
            d = json.loads(r.get("detail") or "{}")
        except (TypeError, ValueError):
            d = {}
        mistakes = d.get("mistakes") if isinstance(d, dict) else 0
        return {"attempt_id": r["id"], "student_id": r["student_id"], "lesson_id": r["lesson_id"],
                "passed": bool(r["passed"]), "stars": int(r["stars"] or 0), "at": r["created_at"],
                "mistakes": int(mistakes) if isinstance(mistakes, int) and mistakes >= 0 else 0,
                "placed": bool(isinstance(d, dict) and d.get("placed"))}

    def attempts(self, sid: str) -> list[dict]:
        return self._all("SELECT * FROM attempts WHERE student_id=? ORDER BY id", (sid,))

    # ------------------------------------------------------------ sessions, events, ratings
    def start_session(self, sid: str) -> int:
        """A child opened their profile. Any session still open on this laptop ends here."""
        self.close_open_sessions()
        t = now()
        rid = self._exec("INSERT INTO sessions(student_id,started_at,last_active_at) VALUES(?,?,?)", (sid, t, t)).lastrowid
        return rid

    def touch(self, sid: str | None) -> None:
        """The child did something: their open session is still going."""
        if sid:
            self._exec("UPDATE sessions SET last_active_at=? WHERE student_id=? AND ended_at IS NULL", (now(), sid))

    def end_session(self, session_id: int, ended: str | None = None) -> None:
        rows = self._all("SELECT * FROM sessions WHERE id=? AND ended_at IS NULL", (session_id,))
        if not rows:
            return
        r = rows[0]
        ended = ended or now()
        self._exec("UPDATE sessions SET ended_at=? WHERE id=?", (ended, session_id))
        # one event per finished session: when, how long, whose
        self.enqueue_sync("session", self._session_payload(dict(r, ended_at=ended)))

    @staticmethod
    def _session_payload(r: dict) -> dict:
        try:
            dur_s = max(0, int((datetime.fromisoformat(r["ended_at"]) - datetime.fromisoformat(r["started_at"])).total_seconds()))
        except (TypeError, ValueError):
            dur_s = 0
        return {"session_id": r["id"], "student_id": r["student_id"], "started_at": r["started_at"],
                "ended_at": r["ended_at"], "duration_s": min(dur_s, 6 * 3600)}

    def _last_activity(self, r: dict) -> str:
        """When a session that nobody ended really stopped: the child's last recorded activity
        before their next session began (older versions did not record activity in the session)."""
        nxt = self._all("SELECT MIN(started_at) AS t FROM sessions WHERE id > ?", (r["id"],))[0]["t"] or "9999"
        last = self._all("SELECT MAX(created_at) AS t FROM attempts WHERE student_id=? AND created_at>=? AND created_at<?",
                         (r["student_id"], r["started_at"], nxt))[0]["t"]
        return max(x for x in (r.get("last_active_at"), last, r["started_at"]) if x)

    def close_open_sessions(self) -> None:
        """End sessions nobody ended (app closed, crash, power cut) at the child's last activity."""
        for r in self._all("SELECT * FROM sessions WHERE ended_at IS NULL"):
            self.end_session(r["id"], self._last_activity(r))

    # "2": the first upload went to the old server, which could not keep the school, sessions or device
    # details; every laptop sends its history once more (the server keeps one row per id, no doubles).
    HISTORY_VERSION = "2"

    def queue_history(self) -> int:
        """Queue every child, finished session and lesson attempt on this laptop, once. Earlier versions
        uploaded only part of this (or nothing, before sync existed); the backend keeps one row per
        session and attempt id, so anything it already has is not counted twice."""
        if self.get_setting("history_queued") == self.HISTORY_VERSION:
            return 0
        n = 0
        # sessions an older version closed at their start (0 minutes): use the child's real last activity
        for r in self._all("SELECT * FROM sessions WHERE ended_at = started_at"):
            end = self._last_activity(r)
            if end != r["ended_at"]:
                self._exec("UPDATE sessions SET ended_at=? WHERE id=?", (end, r["id"]))
        if self._all("SELECT 1 FROM students LIMIT 1"):
            self.enqueue_sync("history", {"students": self._all("SELECT COUNT(*) AS n FROM students")[0]["n"],
                                          "sessions": self._all("SELECT COUNT(*) AS n FROM sessions")[0]["n"],
                                          "attempts": self._all("SELECT COUNT(*) AS n FROM attempts")[0]["n"]})
            # every school this laptop has belonged to (details only: the move history is not replayed)
            for r in self._all("SELECT school_json FROM school_assignment ORDER BY id"):
                self.enqueue_sync("school", {"school": json.loads(r["school_json"])})
            for st in self._all("SELECT id FROM students ORDER BY created_at"):
                self._sync_profile(st["id"])
                n += 1
            for r in self._all("SELECT * FROM sessions WHERE ended_at IS NOT NULL ORDER BY id"):
                self.enqueue_sync("session", self._session_payload(r))
                n += 1
            for r in self._all("SELECT * FROM attempts ORDER BY id"):
                self.enqueue_sync("attempt", self._attempt_payload(r))
                n += 1
        self.set_setting("history_queued", self.HISTORY_VERSION)
        return n

    def share_names(self, on: bool) -> int:
        """Set from pragya.config.json "sync_student_names". When it is switched on, every child's profile
        is sent again once, now with the name (their earlier uploads had none)."""
        self.sync_names = bool(on)
        if not on:
            self.set_setting("names_sent", "0")
            return 0
        if self.get_setting("names_sent") == "1":
            return 0
        rows = self._all("SELECT id FROM students ORDER BY created_at")
        for st in rows:
            self._sync_profile(st["id"])
        self.set_setting("names_sent", "1")
        return len(rows)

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
            (sid, screen[:30], "", round(float(conf), 2), command[:40], source[:20],
             int(latency_ms), 1 if confused else 0, now()),
        ).lastrowid
        self.touch(sid)
        return rid  # local quality numbers only: what the child said is not kept, and nothing is uploaded

    def turn_summary(self) -> dict:
        total = self._all("SELECT COUNT(*) AS n FROM turns")[0]["n"]
        by_src = {r["source"]: r["n"] for r in self._all("SELECT source, COUNT(*) AS n FROM turns GROUP BY source")}
        confused = self._all("SELECT COUNT(*) AS n FROM turns WHERE confused=1")[0]["n"]
        return {"total": total, "by_source": by_src, "confused": confused}

    def rate(self, sid: str, lesson_id: str, face: int) -> None:
        self._exec("INSERT INTO ratings(student_id,lesson_id,face,created_at) VALUES(?,?,?,?)",
                   (sid, lesson_id, int(face), now()))
        # kept on the laptop for the teacher screen only

    # ------------------------------------------------------------ offline sync queue
    def enqueue_sync(self, kind: str, payload: dict) -> int:
        """Queue an event for upload. Every event carries the school it belongs to: the student's
        school for student events, else the laptop's current school ('' if it has none yet)."""
        payload = dict(payload or {})
        if "udise" not in payload:
            sid = payload.get("student_id")
            row = self._all("SELECT school_udise FROM students WHERE id=?", (sid,)) if sid else []
            payload["udise"] = (row[0]["school_udise"] if row else "") or self.school_udise()
        return self._exec(
            "INSERT INTO sync_queue(kind,payload,created_at) VALUES(?,?,?)",
            (kind, json.dumps(payload, ensure_ascii=False), now()),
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

    # ------------------------------------------------------------ school directory, device, school assignment
    SCHOOL_COLS = ("udise", "school_id", "name", "school_type_id", "school_type", "city", "district",
                   "district_code", "state", "zipcode", "country", "ngo_id", "partner_name",
                   "distribution_host_id", "status", "udise_fixed")

    def replace_schools(self, schools: list[dict], source: str) -> None:
        """Swap in a new school list in one transaction (a half-written list is never seen)."""
        cols = self.SCHOOL_COLS
        sql = f"INSERT OR REPLACE INTO schools_cache({','.join(cols)}) VALUES({','.join('?' for _ in cols)})"
        rows = [tuple(int(bool(s.get(c))) if c == "udise_fixed" else s.get(c) for c in cols) for s in schools]
        with self._lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                self.db.execute("DELETE FROM schools_cache")
                self.db.executemany(sql, rows)
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
        self.set_setting("schools_source", source)
        self.set_setting("schools_fetched_at", now())

    def schools(self) -> list[dict]:
        rows = self._all("SELECT * FROM schools_cache ORDER BY name COLLATE NOCASE")
        for r in rows:
            r["udise_fixed"] = bool(r["udise_fixed"])
        return rows

    def school(self, udise: str) -> dict | None:
        rows = self._all("SELECT * FROM schools_cache WHERE udise=?", (str(udise or ""),))
        if not rows:
            return None
        rows[0]["udise_fixed"] = bool(rows[0]["udise_fixed"])
        return rows[0]

    def save_device(self, info: dict, ram_gb: float | None = None) -> dict:
        lid = self.get_setting("laptop_id")
        self._exec("INSERT INTO device(laptop_id,serial_number,mac_address,manufacturer,model,ram_gb,detected_at) "
                   "VALUES(?,?,?,?,?,?,?) ON CONFLICT(laptop_id) DO UPDATE SET serial_number=excluded.serial_number, "
                   "mac_address=excluded.mac_address, manufacturer=excluded.manufacturer, model=excluded.model, "
                   "ram_gb=excluded.ram_gb, detected_at=excluded.detected_at",
                   (lid, info.get("serial_number") or "", info.get("mac_address") or "",
                    info.get("manufacturer") or "", info.get("model") or "", ram_gb, now()))
        return self.device()

    def device(self) -> dict | None:
        rows = self._all("SELECT * FROM device WHERE laptop_id=?", (self.get_setting("laptop_id"),))
        return rows[0] if rows else None

    def current_school(self) -> dict | None:
        rows = self._all("SELECT * FROM school_assignment WHERE ended_at IS NULL ORDER BY id DESC LIMIT 1")
        if rows:
            school = json.loads(rows[0]["school_json"])
            school.update(assigned_at=rows[0]["assigned_at"], assigned_by=rows[0]["assigned_by"])
            return school
        udise = self.get_setting("school_udise")  # registered before the assignment table existed
        if udise and self.get_setting("school_setup_done") == "1":
            return {"udise": udise, "name": self.get_setting("school_name") or "",
                    "school_id": self.get_setting("school_id") or "", "city": self.get_setting("school_city") or "",
                    "district": self.get_setting("school_district") or "",
                    "state": self.get_setting("school_state") or "",
                    "partner_name": self.get_setting("school_partner") or "", "assigned_at": "", "assigned_by": ""}
        return None

    def school_history(self) -> list[dict]:
        out = []
        for r in self._all("SELECT * FROM school_assignment ORDER BY id DESC"):
            school = json.loads(r["school_json"])
            out.append({"udise": r["udise"], "name": school.get("name", ""), "district": school.get("district", ""),
                        "state": school.get("state", ""), "assigned_at": r["assigned_at"],
                        "assigned_by": r["assigned_by"], "ended_at": r["ended_at"]})
        return out

    def assign_school(self, school: dict, assigned_by: str) -> dict:
        """Make `school` this laptop's school: close the old assignment, open a new one, queue it for sync."""
        prev = self.current_school()
        snap = {c: school.get(c) for c in self.SCHOOL_COLS}
        snap["udise_fixed"] = bool(snap["udise_fixed"])
        t = now()
        with self._lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                self.db.execute("UPDATE school_assignment SET ended_at=? WHERE ended_at IS NULL", (t,))
                self.db.execute("INSERT INTO school_assignment(udise,school_json,assigned_at,assigned_by) VALUES(?,?,?,?)",
                                (snap["udise"], json.dumps(snap, ensure_ascii=False), t, assigned_by))
                mirror = {"school_udise": snap["udise"], "school_id": snap["school_id"] or "",
                          "school_name": snap["name"], "school_city": snap["city"] or "",
                          "school_district": snap["district"] or "", "school_state": snap["state"] or "",
                          "school_partner": snap["partner_name"] or "", "school_setup_done": "1",
                          "school_setup_deferred": "0"}
                self.db.executemany("INSERT INTO settings(key,value) VALUES(?,?) "
                                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", list(mirror.items()))
                # Children who started before the laptop had a school belong to this one.
                self.db.execute("UPDATE students SET school_udise=? WHERE school_udise=''", (snap["udise"],))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
        self.enqueue_sync("school_setup", {
            "action": "assign", "school": snap, "device": self.device() or {},
            "assigned_by": assigned_by, "previous_udise": (prev or {}).get("udise", ""),
        })
        return self.current_school()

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
                "school_udise": self.school_udise(), "school_name": self.get_setting("school_name") or "",
                "sessions": sum(r["sessions"] for r in rows)}

    def export_csv(self, lesson_ids: list[str]) -> str:
        """One row per student, one column per lesson (stars, or 'tried'). Excel-friendly."""
        buf = io.StringIO()
        w = csv.writer(buf)
        ov = self.overview(len(lesson_ids))
        w.writerow(["laptop_id", "school_udise", "school", "student", "class", "language", "lessons_done", "stars", "sessions",
                    "last_active", "flag"] + lesson_ids)
        for r in ov["students"]:
            prog = self.progress(r["id"])
            cells = [(str(prog[l]["stars"]) if prog[l]["status"] == "done" else "tried") if l in prog else ""
                     for l in lesson_ids]
            w.writerow([ov["laptop_id"], ov["school_udise"], ov["school_name"], r["name"], r["cls"], r["lang"], r["lessons_done"], r["stars"],
                        r["sessions"], r["last_active"], r["flag"]] + cells)
        return buf.getvalue()


def open_store(data_dir) -> Store:
    os.makedirs(data_dir, exist_ok=True)
    return Store(os.path.join(data_dir, "pragya.db"))
