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
from pathlib import Path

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
CREATE TABLE IF NOT EXISTS badges(
  student_id TEXT NOT NULL, badge_id TEXT NOT NULL, earned_at TEXT NOT NULL, PRIMARY KEY(student_id, badge_id));
CREATE TABLE IF NOT EXISTS skill_scores(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT NOT NULL, skill TEXT NOT NULL, metric TEXT NOT NULL,
  value REAL NOT NULL, lesson_id TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS help_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT NOT NULL, lesson_id TEXT, step INTEGER, kind TEXT NOT NULL,
  level INTEGER DEFAULT 0, seconds INTEGER DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS surveys(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT NOT NULL, wave TEXT NOT NULL, answers TEXT NOT NULL,
  created_at TEXT NOT NULL, UNIQUE(student_id, wave));
CREATE TABLE IF NOT EXISTS day_plans(
  student_id TEXT NOT NULL, day TEXT NOT NULL, warmup TEXT, lessons INTEGER DEFAULT 0, goal_next TEXT,
  closed_at TEXT, PRIMARY KEY(student_id, day));
CREATE TABLE IF NOT EXISTS typing_sessions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, student_id TEXT NOT NULL, source TEXT NOT NULL, level TEXT,
  started_at TEXT, active_seconds INTEGER DEFAULT 0, lines INTEGER DEFAULT 0, chars INTEGER DEFAULT 0,
  errors INTEGER DEFAULT 0, wpm REAL, accuracy REAL, best_wpm REAL, tricky_keys TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_typing_student ON typing_sessions(student_id, created_at);
CREATE TABLE IF NOT EXISTS mentor_reviews(
  id INTEGER PRIMARY KEY AUTOINCREMENT, note TEXT, students INTEGER DEFAULT 0, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_skill_student ON skill_scores(student_id, skill);
CREATE INDEX IF NOT EXISTS ix_attempts_student ON attempts(student_id);
CREATE INDEX IF NOT EXISTS ix_events_student ON events(student_id);
CREATE INDEX IF NOT EXISTS ix_sync_pending ON sync_queue(synced_at);
CREATE INDEX IF NOT EXISTS ix_turns_student ON turns(student_id);
"""

DEFAULT_TEACHER_PIN = "123456"
IDLE_END_S = 15 * 60  # a session with no activity for this long is over (idle time is not learning time)
_ACTIVE_KINDS = {"skill", "help", "typing", "badge", "survey", "day"}  # records that show a child is busy


def _num(v):
    return round(float(v), 1) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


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
        restored = False
        try:
            ok = self.db.execute("PRAGMA quick_check").fetchone()
            if ok and ok[0] != "ok":
                raise sqlite3.DatabaseError(ok[0])
        except sqlite3.DatabaseError:
            self.db.close()
            bak = Path(path).with_suffix(".db.bak")
            if bak.is_file():
                import shutil
                for extra in ("-wal", "-shm"):  # the broken file's journal must not be replayed onto the backup
                    try:
                        os.remove(str(path) + extra)
                    except OSError:
                        pass
                shutil.copy2(str(bak), str(path))
                restored = True
            self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
            self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript(SCHEMA)
        if restored:
            self._after_restore()
        self._migrate()
        self._daily_backup(path)
        if self.get_setting("teacher_pin_hash") is None:
            self.set_teacher_pin(DEFAULT_TEACHER_PIN, must_change=True)
        if self.get_setting("laptop_id") is None:
            self.set_setting("laptop_id", "LAPTOP-" + secrets.token_hex(6).upper())
        self._pin_fails, self._pin_locked_until = 0, 0.0
        self.sync_names = False  # send student names to the backend? set from pragya.config.json "sync_student_names"
        self.close_open_sessions()  # the app was closed or crashed while a child was learning
        self.queue_history()        # once per laptop: everything learned so far, in today's upload format
        self._prune()

    def _after_restore(self) -> None:
        """The backup is up to a day old, so its counters are behind what the server already has. New records
        must not reuse those numbers: the server keeps one record per number and would drop (or overwrite) them."""
        self.db.execute("UPDATE sqlite_sequence SET seq = seq + 1000000")
        tables = [r[0] for r in self.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND sql LIKE '%AUTOINCREMENT%'").fetchall()]
        for t in tables:  # a table still empty in the backup has no counter yet
            self.db.execute("INSERT INTO sqlite_sequence(name, seq) SELECT ?, 1000000 "
                            "WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name=?)", (t, t))

    def close(self) -> None:
        """Waits for a query another thread is running (the sync), then closes. Closing in the middle of one
        crashed Python itself (seen in the tests; the same could happen when the app closes during a sync)."""
        got = self._lock.acquire(timeout=5.0) if hasattr(self, "_lock") else False
        try:
            self.db.close()
        except Exception:  # noqa: BLE001
            pass
        finally:
            if got:
                self._lock.release()

    def __del__(self) -> None:
        self.close()

    def _daily_backup(self, path: str) -> None:
        """Keep one safe daily backup (pragya.db.bak) so a power cut cannot lose all student progress."""
        if not path or path == ":memory:":
            return
        try:
            bak = Path(path).with_suffix(".db.bak")
            if bak.is_file() and (time.time() - bak.stat().st_mtime) < 86400:
                return
            dst = sqlite3.connect(str(bak))
            self.db.backup(dst)
            dst.close()
        except Exception:  # noqa: BLE001
            pass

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
        dp_cols = {r[1] for r in self.db.execute("PRAGMA table_info(day_plans)").fetchall()}
        if "target_json" not in dp_cols:
            self.db.execute("ALTER TABLE day_plans ADD COLUMN target_json TEXT NOT NULL DEFAULT ''")
        if "locked_at" not in dp_cols:
            self.db.execute("ALTER TABLE day_plans ADD COLUMN locked_at TEXT NOT NULL DEFAULT ''")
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

    def laptop_key(self) -> str:
        """This laptop's own secret for the server, made here once. The server registers it at the first upload, so
        the token all laptops share can be changed later without cutting this laptop off."""
        self._exec("INSERT OR IGNORE INTO settings(key,value) VALUES('laptop_key',?)", (secrets.token_urlsafe(32),))
        return self.get_setting("laptop_key")

    # ------------------------------------------------------------ students
    def students(self, all_schools: bool = False) -> list[dict]:
        """Students of the laptop's current school (a moved laptop does not show the old school's children)."""
        if all_schools:
            return self._all("SELECT * FROM students WHERE archived=0 ORDER BY created_at")
        return self._all("SELECT * FROM students WHERE archived=0 AND school_udise=? ORDER BY created_at",
                         (self.school_udise(),))

    def student_cards(self) -> dict:
        """For the "who is learning today?" page: each child's stars, lessons done, days studied and last day."""
        out: dict = {}
        for r in self._all("SELECT student_id AS s, COALESCE(SUM(CASE WHEN status='done' THEN stars END),0) AS stars, "
                           "SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) AS done FROM progress GROUP BY student_id"):
            out.setdefault(r["s"], {}).update(stars=int(r["stars"] or 0), done=int(r["done"] or 0))
        for r in self._all("SELECT student_id AS s, COUNT(DISTINCT substr(created_at,1,10)) AS days, MAX(created_at) AS last "
                           "FROM attempts GROUP BY student_id"):
            out.setdefault(r["s"], {}).update(days=int(r["days"] or 0), last=(r["last"] or "")[:10])
        return out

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
        d = detail if isinstance(detail, dict) else {}
        for metric in ("wpm", "accuracy"):  # typing results: kept as skill scores, for the progress chart
            if isinstance(d.get(metric), (int, float)) and not d.get("fluency"):
                self.add_skill(sid, "typing", metric, float(d[metric]), lesson_id)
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
                "placed": bool(isinstance(d, dict) and d.get("placed")),
                "wpm": _num(d.get("wpm")) if isinstance(d, dict) and not d.get("fluency") else None,
                "accuracy": _num(d.get("accuracy")) if isinstance(d, dict) else None,
                # Finished without any hint, "together" or teacher: the concept note's "independently".
                # None: not known (an older app, or marked done by the placement check).
                "helped": bool(d["helped"]) if isinstance(d, dict) and "helped" in d and not d.get("placed") else None}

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
        if not ended:
            ended = now()
            last = self._last_activity(r)
            try:  # left open with nobody using it: the session ended at the last thing the child did
                if (datetime.fromisoformat(ended) - datetime.fromisoformat(last)).total_seconds() > IDLE_END_S:
                    ended = last
            except (TypeError, ValueError):
                pass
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
        self.touch(sid)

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

    # ------------------------------------------------------------ Pragati didi: badges, skills, help, surveys, days
    BADGES = ("first_words", "first_lesson", "first_real", "streak_3", "streak_7",
              "typing_10", "typing_20", "sharp_90", "no_help", "brave",
              "typing_week", "prompt_pro", "capstone")

    def award_badge(self, sid: str, badge_id: str) -> bool:
        """True only the first time (so the celebration plays once)."""
        if badge_id not in self.BADGES or not self.student(sid):
            return False
        t = now()
        cur = self._exec("INSERT OR IGNORE INTO badges(student_id,badge_id,earned_at) VALUES(?,?,?)", (sid, badge_id, t))
        if not cur.rowcount:
            return False
        self.enqueue_sync("badge", {"student_id": sid, "badge_id": badge_id, "at": t})
        return True

    def badges(self, sid: str) -> list[dict]:
        return self._all("SELECT badge_id, earned_at FROM badges WHERE student_id=? ORDER BY earned_at", (sid,))

    def add_skill(self, sid: str, skill: str, metric: str, value: float, lesson_id: str | None = None) -> None:
        t = now()
        sid_ = self._exec("INSERT INTO skill_scores(student_id,skill,metric,value,lesson_id,created_at) VALUES(?,?,?,?,?,?)",
                          (sid, skill[:30], metric[:30], float(value), lesson_id, t)).lastrowid
        self.enqueue_sync("skill", {"score_id": sid_, "student_id": sid, "skill": skill[:30], "metric": metric[:30],
                                    "value": round(float(value), 2), "lesson_id": lesson_id, "at": t})

    def skill_history(self, sid: str, skill: str, metric: str, limit: int = 30) -> list[dict]:
        rows = self._all("SELECT value, lesson_id, created_at FROM skill_scores WHERE student_id=? AND skill=? AND metric=? "
                         "ORDER BY id DESC LIMIT ?", (sid, skill, metric, int(limit)))
        return rows[::-1]

    def log_help(self, sid: str, lesson_id: str | None, step: int, kind: str, level: int, seconds: int) -> None:
        """A hint, a "do it together", or a child stuck long enough to tell the teacher."""
        t = now()
        hid = self._exec("INSERT INTO help_events(student_id,lesson_id,step,kind,level,seconds,created_at) VALUES(?,?,?,?,?,?,?)",
                         (sid, lesson_id, int(step or 0), kind[:20], int(level or 0), int(seconds or 0), t)).lastrowid
        self.enqueue_sync("help", {"help_id": hid, "student_id": sid, "lesson_id": lesson_id, "step": int(step or 0),
                                   "kind": kind[:20], "level": int(level or 0), "seconds": int(seconds or 0), "at": t})

    def save_survey(self, sid: str, wave: str, answers: dict) -> bool:
        clean = {str(k)[:20]: int(v) for k, v in (answers or {}).items() if isinstance(v, int) and 1 <= v <= 3}
        if wave not in ("start", "week4", "week8") or not clean:
            return False
        t = now()
        cur = self._exec("INSERT OR IGNORE INTO surveys(student_id,wave,answers,created_at) VALUES(?,?,?,?)",
                         (sid, wave, json.dumps(clean), t))
        if cur.rowcount:
            self.enqueue_sync("survey", {"student_id": sid, "wave": wave, "answers": clean, "at": t})
        return bool(cur.rowcount)

    def close_day(self, sid: str, day: str, lessons: int, goal_next: str, warmup: str = "") -> None:
        t = now()
        self._exec("INSERT INTO day_plans(student_id,day,warmup,lessons,goal_next,closed_at) VALUES(?,?,?,?,?,?) "
                   "ON CONFLICT(student_id,day) DO UPDATE SET lessons=?, goal_next=?, closed_at=?, "
                   "warmup=COALESCE(NULLIF(?, ''), warmup)",
                   (sid, day, warmup, int(lessons), goal_next[:120], t, int(lessons), goal_next[:120], t, warmup))
        self.enqueue_sync("day", {"student_id": sid, "day": day, "lessons": int(lessons), "goal_next": goal_next[:120],
                                  "warmup": warmup, "at": t})

    def lock_day_target(self, sid: str, day: str, plan: dict) -> dict:
        """Lock a structured daily target for `day` (usually tomorrow) so the child starts right there."""
        if not self.student(sid) or not isinstance(plan, dict):
            return {"ok": False}
        clean_plan = {
            "id": str(plan.get("id") or "custom")[:40],
            "title": plan.get("title") if isinstance(plan.get("title"), dict) else str(plan.get("title") or "")[:120],
            "items": [
                {k: it.get(k) for k in ("kind", "id", "title", "minutes") if k in it}
                for it in (plan.get("items") or [])[:5]
                if isinstance(it, dict)
            ],
        }
        t = now()
        raw = json.dumps(clean_plan, ensure_ascii=False)
        self._exec("INSERT INTO day_plans(student_id,day,target_json,locked_at) VALUES(?,?,?,?) "
                   "ON CONFLICT(student_id,day) DO UPDATE SET target_json=?, locked_at=?",
                   (sid, str(day)[:10], raw, t, raw, t))
        self.enqueue_sync("day_lock", {"student_id": sid, "day": str(day)[:10], "plan": clean_plan, "at": t})
        return {"ok": True, "day": str(day)[:10], "plan": clean_plan, "locked_at": t}

    def resend_day_targets(self) -> int:
        """Once: older servers did not keep the targets this laptop sent, so send them again."""
        if self.get_setting("day_targets_resent") == "1":
            return 0
        n = 0
        for r in self._all("SELECT student_id, day, target_json, locked_at FROM day_plans WHERE target_json<>'' ORDER BY day"):
            try:
                plan = json.loads(r["target_json"])
            except ValueError:
                continue
            self.enqueue_sync("day_lock", {"student_id": r["student_id"], "day": r["day"], "plan": plan, "at": r["locked_at"]})
            n += 1
        self.set_setting("day_targets_resent", "1")
        return n

    def mark_warmup(self, sid: str, day: str, warmup: str) -> None:
        self._exec("INSERT INTO day_plans(student_id,day,warmup) VALUES(?,?,?) "
                   "ON CONFLICT(student_id,day) DO UPDATE SET warmup=?", (sid, day, warmup[:40], warmup[:40]))

    def learner_summary(self, sid: str, today: str) -> dict:
        """Everything the child's own screens need: streak, today's lessons, badges, typing, surveys, goal."""
        days = {r["d"] for r in self._all(
            "SELECT DISTINCT substr(created_at,1,10) AS d FROM attempts WHERE student_id=? AND passed=1 "
            "UNION SELECT DISTINCT substr(started_at,1,10) FROM sessions WHERE student_id=? AND ended_at > started_at",
            (sid, sid))}
        from datetime import date, timedelta
        d = date.fromisoformat(today)
        if today not in days:
            d -= timedelta(days=1)
        streak = 0
        while d.isoformat() in days:
            streak += 1
            d -= timedelta(days=1)
        lessons_today = self._all("SELECT COUNT(DISTINCT lesson_id) AS n FROM attempts WHERE student_id=? AND passed=1 "
                                  "AND lesson_id NOT LIKE 'mission:%' AND lesson_id NOT LIKE 'guide:%' "
                                  "AND lesson_id NOT LIKE 'day1:%' "  # the Day 1 tour is not a lesson
                                  "AND substr(created_at,1,10)=?", (sid, today))[0]["n"]
        missions_done = [r["lesson_id"].split(":", 1)[1] for r in self._all(
            "SELECT lesson_id FROM progress WHERE student_id=? AND status='done' AND lesson_id LIKE 'mission:%'", (sid,))]
        missions_today = self._all("SELECT COUNT(DISTINCT lesson_id) AS n FROM attempts WHERE student_id=? AND passed=1 "
                                   "AND lesson_id LIKE 'mission:%' AND substr(created_at,1,10)=?", (sid, today))[0]["n"]
        tour_done = bool(self._all("SELECT 1 FROM progress WHERE student_id=? AND status='done' "
                                   "AND lesson_id IN ('guide:desktop_tour','day1:tour')", (sid,)))
        plan = self._all("SELECT * FROM day_plans WHERE student_id=? AND day<? AND goal_next IS NOT NULL AND goal_next<>'' "
                         "ORDER BY day DESC LIMIT 1", (sid, today))
        todays = self._all("SELECT * FROM day_plans WHERE student_id=? AND day=?", (sid, today))
        future = self._all("SELECT day, target_json, locked_at FROM day_plans WHERE student_id=? AND day>? "
                           "AND locked_at<>'' AND target_json<>'' ORDER BY day ASC LIMIT 1", (sid, today))
        locked_target = None
        if todays and todays[0].get("target_json"):
            try:
                locked_target = json.loads(todays[0]["target_json"])
            except ValueError:
                locked_target = None
        tomorrow_locked = None
        if future:
            try:
                tomorrow_locked = {"day": future[0]["day"], "plan": json.loads(future[0]["target_json"]),
                                   "locked_at": future[0]["locked_at"]}
            except ValueError:
                tomorrow_locked = None
        st = self.student(sid) or {}
        return {"streak": streak, "lessons_today": lessons_today, "badges": self.badges(sid),
                "missions_done": missions_done, "missions_today": missions_today, "tour_done": tour_done,
                "locked_target": locked_target, "tomorrow_locked": tomorrow_locked,
                "wpm": self.skill_history(sid, "typing", "wpm", 12),
                "accuracy": self.skill_history(sid, "typing", "accuracy", 12),
                "surveys": [r["wave"] for r in self._all("SELECT wave FROM surveys WHERE student_id=?", (sid,))],
                "goal_today": plan[0]["goal_next"] if plan else "",
                "warmup_done": bool(todays and todays[0]["warmup"]),
                "closed_today": bool(todays and todays[0]["closed_at"]),
                "attempts": self._all("SELECT lesson_id, passed, stars, detail, created_at FROM attempts WHERE student_id=? "
                                      "ORDER BY id DESC LIMIT 200", (sid,)),
                "help_count": self._all("SELECT COUNT(*) AS n FROM help_events WHERE student_id=?", (sid,))[0]["n"],
                "typing_today_min": self._all(
                    "SELECT COALESCE(SUM(value),0) AS m FROM skill_scores WHERE student_id=? AND skill='typing' "
                    "AND metric='minutes' AND substr(created_at,1,10)=?", (sid, today))[0]["m"],
                "typing_days": self.typing_days(sid),
                # days the child studied (a lesson, a task or typing): "Day 5" of their course
                "study_days": self._all(
                    "SELECT COUNT(DISTINCT d) AS n FROM (SELECT substr(created_at,1,10) AS d FROM attempts WHERE student_id=? "
                    "UNION SELECT substr(created_at,1,10) FROM skill_scores WHERE student_id=? AND skill='typing')", (sid, sid))[0]["n"],
                # lessons finished for the first time today: today's plan is made without them, so it stays the same all day
                "new_today": [r["lesson_id"] for r in self._all(
                    "SELECT lesson_id FROM attempts WHERE student_id=? AND passed=1 GROUP BY lesson_id "
                    "HAVING substr(MIN(created_at),1,10)=?", (sid, today))],
                "studied_today": bool(self._all(
                    "SELECT 1 FROM attempts WHERE student_id=? AND substr(created_at,1,10)=? UNION "
                    "SELECT 1 FROM skill_scores WHERE student_id=? AND skill='typing' AND substr(created_at,1,10)=? LIMIT 1",
                    (sid, today, sid, today))),
                "typing": self.typing_stats(sid, today),
                "coach_today": self._all("SELECT COUNT(*) AS n FROM skill_scores WHERE student_id=? AND skill IN ('prompt','coach') "
                                         "AND substr(created_at,1,10)=?", (sid, today))[0]["n"],
                # AI coach lessons passed (lesson_id = the lesson, value = quiz score in %)
                "coach": {r["lesson_id"]: r["v"] for r in self._all(
                    "SELECT lesson_id, MAX(value) AS v FROM skill_scores WHERE student_id=? AND skill='coach' AND metric='quiz' "
                    "AND lesson_id IS NOT NULL GROUP BY lesson_id", (sid,))},
                "prompt_best": self._all("SELECT COALESCE(MAX(value),0) AS v FROM skill_scores WHERE student_id=? "
                                         "AND skill='prompt' AND metric='parts'", (sid,))[0]["v"],
                "capstone": {m: bool(self._all("SELECT 1 FROM skill_scores WHERE student_id=? AND skill='capstone' AND metric=?",
                                               (sid, m))) for m in ("built", "presented")},
                "created_at": st.get("created_at", "")}

    TYPING_GOAL_MIN = 10  # minutes of typing practice a day

    def add_typing_session(self, sid: str, d: dict) -> dict | None:
        """One typing practice (Typing gym, a typing lesson or a warm-up), with what the child really typed.
        wpm = correct characters / 5 per minute of typing; accuracy = correct / typed characters.
        type_seconds: the time between the first and the last key of each line. The rest of active_seconds is reading
        a new word or listening to Didi, which must not make the child look slow."""
        if not self.student(sid):
            return None
        num = lambda k, lo, hi: max(lo, min(hi, float(d.get(k) or 0)))  # noqa: E731
        lines, chars, errors = int(num("lines", 0, 9999)), int(num("chars", 0, 99999)), int(num("errors", 0, 99999))
        secs = int(num("active_seconds", 0, 4 * 3600))
        if not lines or not chars or secs < 5:
            return None  # nothing typed: nothing to keep (and no fake praise)
        acc = round(100.0 * max(0, chars - errors) / chars, 1)
        typed = num("type_seconds", 0, secs) or secs
        wpm = round(min(150.0, max(0, chars - errors) / 5 / (typed / 60)), 1)
        best = round(min(150.0, num("best_wpm", 0, 150)), 1) or wpm
        tricky = {str(k)[:2]: int(v) for k, v in (d.get("tricky_keys") or {}).items() if isinstance(v, (int, float)) and v > 0}
        tricky = dict(sorted(tricky.items(), key=lambda x: -x[1])[:5])
        source = str(d.get("source") or "gym")[:10]
        t = now()
        row = dict(student_id=sid, source=source, level=str(d.get("level") or "")[:20], started_at=str(d.get("started_at") or t)[:40],
                   active_seconds=secs, lines=lines, chars=chars, errors=errors, wpm=wpm, accuracy=acc, best_wpm=best,
                   tricky_keys=json.dumps(tricky), created_at=t)
        tid = self._exec(f"INSERT INTO typing_sessions({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values())).lastrowid
        self.enqueue_sync("typing", dict(row, session_id=tid, tricky_keys=tricky, at=t))
        self.add_skill(sid, "typing", "minutes", round(secs / 60, 1), f"{source}:{row['level']}")
        if source != "lesson":  # a lesson's speed is already kept with the lesson attempt
            self.add_skill(sid, "typing", "wpm", wpm, f"{source}:{row['level']}")
            self.add_skill(sid, "typing", "accuracy", acc, f"{source}:{row['level']}")
        return dict(row, id=tid, tricky_keys=tricky)

    def typing_stats(self, sid: str, today: str) -> dict:
        """Today's minutes against the daily goal, personal bests and the last sessions, for the Typing gym."""
        rows = self._all("SELECT * FROM typing_sessions WHERE student_id=? ORDER BY id DESC LIMIT 30", (sid,))
        for r in rows:
            r["tricky_keys"] = json.loads(r["tricky_keys"] or "{}")
        tdy = [r for r in rows if str(r["created_at"])[:10] == today]
        prev = [r for r in rows if str(r["created_at"])[:10] < today]
        keys: dict = {}
        for r in rows[:5]:
            for k, v in r["tricky_keys"].items():
                keys[k] = keys.get(k, 0) + v
        return {"goal_min": self.TYPING_GOAL_MIN, "today_min": round(sum(r["active_seconds"] for r in tdy) / 60, 1),
                "today_sessions": len(tdy), "today_wpm": max((r["wpm"] for r in tdy), default=None),
                "best_wpm": max((r["wpm"] for r in rows), default=None), "best_accuracy": max((r["accuracy"] for r in rows), default=None),
                "last_day_wpm": prev[0]["wpm"] if prev else None, "days": self.typing_days(sid),
                "tricky_keys": [k for k, _ in sorted(keys.items(), key=lambda x: -x[1])[:5]],
                "recent": [{k: r[k] for k in ("wpm", "accuracy", "active_seconds", "lines", "level", "source", "created_at")} for r in rows[:10]][::-1]}

    def typing_days(self, sid: str, min_minutes: float = 9.5) -> int:
        """Days with a (nearly) full 10-minute typing practice: Stage 2's daily habit."""
        return self._all("SELECT COUNT(*) AS n FROM (SELECT substr(created_at,1,10) d FROM skill_scores WHERE student_id=? "
                         "AND skill='typing' AND metric='minutes' GROUP BY d HAVING SUM(value) >= ?)", (sid, min_minutes))[0]["n"]

    def my_words(self, sid: str) -> dict:
        """Words from the child's own life for typing practice. Kept on this laptop only, never uploaded."""
        try:
            return json.loads(self.get_setting(f"words:{sid}") or "{}")
        except ValueError:
            return {}

    def set_my_words(self, sid: str, words: dict) -> dict:
        keep = {}
        for k in ("place", "family", "likes", "school", "dream"):
            v = " ".join(str((words or {}).get(k) or "").split())[:60]
            if v:
                keep[k] = v
        self.set_setting(f"words:{sid}", json.dumps(keep, ensure_ascii=False))
        return keep

    def typing_course(self, sid: str) -> dict:
        """The typing course (ui/content/typing.json) of one child: stars per lesson, words learnt, where they started."""
        try:
            c = json.loads(self.get_setting(f"typing:{sid}") or "{}")
        except ValueError:
            c = {}
        return {"lessons": c.get("lessons") or {}, "words": c.get("words") or {}, "start": c.get("start") or ""}

    def save_typing_course(self, sid: str, d: dict) -> dict:
        """One finished lesson is added to what is there: the best stars and speed stay, words count up."""
        c = self.typing_course(sid)
        num = lambda k, hi: max(0, min(hi, int(float(d.get(k) or 0))))  # noqa: E731
        lid = str(d.get("lesson") or "")[:20]
        if lid:
            old = c["lessons"].get(lid) or {}
            c["lessons"][lid] = {"s": max(num("stars", 3), old.get("s", 0)), "wpm": max(num("wpm", 150), old.get("wpm", 0)),
                                 "acc": max(num("accuracy", 100), old.get("acc", 0)), "n": old.get("n", 0) + 1, "at": now()}
        for w, v in list((d.get("words") or {}).items())[:60]:  # +1 remembered, -1 forgotten: 1 (new) to 5 (known well)
            w = str(w)[:30]
            if w in c["words"] or len(c["words"]) < 500:
                c["words"][w] = max(1, min(5, c["words"].get(w, 1) + (1 if v and v > 0 else -1 if v and v < 0 else 0)))
        if d.get("start"):
            c["start"] = str(d["start"])[:20]
        self.set_setting(f"typing:{sid}", json.dumps(c, ensure_ascii=False))
        return c

    def teacher_week(self, since: str) -> list[dict]:
        """The weekly mentor review: one row per child, for the days since `since` (ISO date)."""
        out = []
        for st in self.students():
            sid = st["id"]
            q = lambda sql, *a: self._all(sql, (sid, *a))  # noqa: E731
            passed = q("SELECT lesson_id, detail FROM attempts WHERE student_id=? AND passed=1 AND created_at>=?", since)
            helped = 0
            for r in passed:
                try:
                    helped += bool(json.loads(r["detail"] or "{}").get("helped"))
                except ValueError:
                    pass
            wpm = q("SELECT value FROM skill_scores WHERE student_id=? AND skill='typing' AND metric='wpm' ORDER BY id")
            stuck = q("SELECT lesson_id FROM help_events WHERE student_id=? AND kind='mentor' AND created_at>=? ORDER BY id DESC", since)
            last = q("SELECT MAX(created_at) AS t FROM attempts WHERE student_id=?")[0]["t"]
            out.append({
                "id": sid, "name": st["name"], "avatar": st.get("avatar"), "cls": st.get("cls"), "last_active": last,
                "lessons_week": len({r["lesson_id"] for r in passed}), "lessons_alone": len(passed) - helped,
                "minutes_week": round(q("SELECT COALESCE(SUM((julianday(ended_at)-julianday(started_at))*1440),0) AS m FROM sessions "
                                        "WHERE student_id=? AND started_at>=? AND ended_at>started_at", since)[0]["m"], 1),
                "typing_min_week": round(q("SELECT COALESCE(SUM(value),0) AS m FROM skill_scores WHERE student_id=? AND skill='typing' "
                                           "AND metric='minutes' AND created_at>=?", since)[0]["m"], 1),
                "wpm_first": wpm[0]["value"] if wpm else None, "wpm_latest": wpm[-1]["value"] if wpm else None,
                "badges_week": [r["badge_id"] for r in q("SELECT badge_id FROM badges WHERE student_id=? AND earned_at>=?", since)],
                "hints_week": q("SELECT COUNT(*) AS n FROM help_events WHERE student_id=? AND created_at>=?", since)[0]["n"],
                "stuck_on": sorted({r["lesson_id"] for r in stuck if r["lesson_id"]}),
                "confidence": {r["wave"]: json.loads(r["answers"]) for r in q("SELECT wave, answers FROM surveys WHERE student_id=?")},
                "capstone": [r["metric"] for r in q("SELECT DISTINCT metric FROM skill_scores WHERE student_id=? AND skill='capstone'")],
            })
        return out

    def mentor_review(self, note: str, students: int) -> dict:
        """The teacher's weekly check-in with the group (concept note: a human mentor reviews once a week)."""
        t = now()
        rid = self._exec("INSERT INTO mentor_reviews(note,students,created_at) VALUES(?,?,?)",
                         (str(note or "")[:500], int(students or 0), t)).lastrowid
        self.enqueue_sync("review", {"review_id": rid, "note": str(note or "")[:500], "students": int(students or 0), "at": t})
        return {"id": rid, "at": t}

    def last_mentor_review(self) -> dict | None:
        rows = self._all("SELECT * FROM mentor_reviews ORDER BY id DESC LIMIT 1")
        return rows[0] if rows else None

    # ------------------------------------------------------------ offline sync queue
    def enqueue_sync(self, kind: str, payload: dict) -> int:
        """Queue an event for upload. Every event carries the school it belongs to: the student's
        school for student events, else the laptop's current school ('' if it has none yet)."""
        payload = dict(payload or {})
        if kind in _ACTIVE_KINDS:
            self.touch(payload.get("student_id"))  # typing, help, badges...: the session is still going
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

    def overview(self, lesson_count: int, class_lessons: dict[int, list[str]] | None = None) -> dict:
        """class_lessons: the computer syllabus lessons of each class; a student's total has those of their own class."""
        rows = []
        class_lessons = class_lessons or {}
        of_a_class = {lid for ids in class_lessons.values() for lid in ids}
        week_ago = datetime.now(timezone.utc) - timedelta(days=7)
        for s in self.students():
            prog = self.progress(s["id"])
            att = self.attempts(s["id"])
            sess = self._all("SELECT started_at FROM sessions WHERE student_id=?", (s["id"],))
            last = max([a["created_at"] for a in att] + [x["started_at"] for x in sess] + [s["created_at"]])
            done = [p for p in prog.values() if p["status"] == "done"]
            lesson_done = [p for p in done if not p["lesson_id"].startswith(("mission:", "guide:", "day1:"))]
            mine = class_lessons.get(int(s["cls"] or 0), [])
            counted = [p for p in lesson_done if p["lesson_id"] not in of_a_class or p["lesson_id"] in mine]
            missions_done = sum(1 for p in done if p["lesson_id"].startswith("mission:"))
            tour_done = any(p["lesson_id"] in ("guide:desktop_tour", "day1:tour") for p in done)
            stuck = [lid for lid, p in prog.items() if p["status"] != "done" and p["attempts"] >= 3]
            inactive = datetime.fromisoformat(last) < week_ago
            rows.append({
                "id": s["id"], "name": s["name"], "cls": s["cls"], "avatar": s["avatar"], "lang": s["lang"],
                "lessons_done": len(counted), "lessons_total": lesson_count + len(mine),
                "missions_done": missions_done, "tour_done": tour_done,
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

    def export_csv(self, lesson_ids: list[str], class_lessons: dict[int, list[str]] | None = None) -> str:
        """One row per student, one column per lesson (stars, or 'tried'). Excel-friendly."""
        buf = io.StringIO()
        w = csv.writer(buf)
        ov = self.overview(len(lesson_ids), class_lessons)
        here = {int(r["cls"] or 0) for r in ov["students"]}  # columns only for the classes on this laptop
        lesson_ids = list(lesson_ids) + [lid for c, ids in sorted((class_lessons or {}).items()) if c in here for lid in ids]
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
