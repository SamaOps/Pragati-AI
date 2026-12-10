"""Lightweight receiver for pseudonymous offline-sync batches from Pragati AI laptops.

Deployable on Render (connected to Supabase Postgres or Render Postgres) with zero EC2 setup.
"""
from __future__ import annotations

import csv
import hmac
import io
import os
import re
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import psycopg
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
SYNC_TOKEN = os.environ.get("SYNC_TOKEN", "").strip()
# Reading reports (children's data, names) needs its own token, which never goes on a laptop. Until it is
# set on the server, the laptops' SYNC_TOKEN still works for reading (as before).
REPORT_TOKEN = os.environ.get("REPORT_TOKEN", "").strip()
ALLOWED_KINDS = {"attempt", "turn", "rating", "student_profile", "session", "school_setup", "school", "history"}


class SyncEventIn(BaseModel):
    id: int
    kind: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str | None = None


class SyncBatchIn(BaseModel):
    laptop_id: str = Field(min_length=1, max_length=120)
    school: str = Field(default="", max_length=200)
    udise: str = Field(default="", max_length=40)
    school_id: str = Field(default="", max_length=40)
    city: str = Field(default="", max_length=80)
    district: str = Field(default="", max_length=80)
    state: str = Field(default="", max_length=80)
    partner_name: str = Field(default="", max_length=120)
    school_details: dict[str, Any] = Field(default_factory=dict)
    device: dict[str, Any] = Field(default_factory=dict)
    app_version: str = Field(default="", max_length=40)
    events: list[SyncEventIn] = Field(default_factory=list, max_length=200)


def _token_ok(authorization: str | None, token: str) -> bool:
    return bool(authorization) and hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode())


def _check_auth(authorization: str | None) -> None:
    """Laptops uploading (POST /sync)."""
    if SYNC_TOKEN and not _token_ok(authorization, SYNC_TOKEN):
        raise HTTPException(status_code=401, detail="unauthorized")


def _check_read(authorization: str | None) -> None:
    """The team reading reports: REPORT_TOKEN when it is set, else SYNC_TOKEN."""
    token = REPORT_TOKEN or SYNC_TOKEN
    if token and not _token_ok(authorization, token):
        raise HTTPException(status_code=401, detail="unauthorized")


def _connect() -> psycopg.Connection:
    if not DATABASE_URL:
        raise HTTPException(status_code=500, detail="DATABASE_URL not configured")
    return psycopg.connect(DATABASE_URL)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Ensure schema exists if DATABASE_URL is configured at boot
    if DATABASE_URL:
        schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
        with open(schema_path, "r", encoding="utf-8") as f:
            sql = f.read()
        with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
            conn.execute(sql)
    yield


app = FastAPI(title="Pragati Sync Backend", version="1.0.0", lifespan=lifespan)


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "Pragati Sync Backend", "status": "ok", "health": "/health", "sync": "POST /sync",
            "report": "GET /report (Authorization: Bearer <REPORT_TOKEN>)", "analytics": "GET /analytics"}


@app.get("/analytics")
@app.get("/dashboard")
def analytics_page() -> FileResponse:
    """Serve the live pilot analytics dashboard (reads /report with the team's token)."""
    return FileResponse(os.path.join(os.path.dirname(__file__), "analytics.html"))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _txt(value: Any, limit: int = 120) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _udise(value: Any) -> str:
    """11-digit UDISE, restoring a lost leading 0; '' when invalid."""
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 10:
        digits = "0" + digits
    return digits if len(digits) == 11 else ""


def _upsert_school(cur, school: dict[str, Any]) -> str:
    """Save a school (and its partner) as the laptop saw it. Returns its UDISE, or '' if invalid."""
    udise = _udise(school.get("udise"))
    name = _txt(school.get("name"), 200)
    if not udise or not name:
        return ""
    ngo_id = _txt(school.get("ngo_id"), 40) or None
    if ngo_id:
        cur.execute(
            """INSERT INTO partners (ngo_id, name) VALUES (%s, %s)
               ON CONFLICT (ngo_id) DO UPDATE SET
                 name = CASE WHEN EXCLUDED.name <> '' THEN EXCLUDED.name ELSE partners.name END, updated_at = now()""",
            (ngo_id, _txt(school.get("partner_name"))),
        )
    try:
        type_id = int(school.get("school_type_id")) if school.get("school_type_id") not in (None, "") else None
    except (TypeError, ValueError):
        type_id = None
    cur.execute(
        """INSERT INTO schools (udise, sama_school_id, name, school_type_id, school_type, city, district,
                                district_code, state, zipcode, country, ngo_id, distribution_host_id, status, udise_fixed)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (udise) DO UPDATE SET
             sama_school_id = COALESCE(NULLIF(EXCLUDED.sama_school_id, ''), schools.sama_school_id),
             name = EXCLUDED.name,
             school_type_id = COALESCE(EXCLUDED.school_type_id, schools.school_type_id),
             school_type = COALESCE(NULLIF(EXCLUDED.school_type, ''), schools.school_type),
             city = COALESCE(NULLIF(EXCLUDED.city, ''), schools.city),
             district = COALESCE(NULLIF(EXCLUDED.district, ''), schools.district),
             district_code = COALESCE(NULLIF(EXCLUDED.district_code, ''), schools.district_code),
             state = COALESCE(NULLIF(EXCLUDED.state, ''), schools.state),
             zipcode = COALESCE(NULLIF(EXCLUDED.zipcode, ''), schools.zipcode),
             ngo_id = COALESCE(EXCLUDED.ngo_id, schools.ngo_id),
             distribution_host_id = COALESCE(NULLIF(EXCLUDED.distribution_host_id, ''), schools.distribution_host_id),
             status = EXCLUDED.status, udise_fixed = EXCLUDED.udise_fixed, updated_at = now()""",
        (
            udise, _txt(school.get("school_id"), 40), name, type_id, _txt(school.get("school_type"), 60),
            _txt(school.get("city"), 80), _txt(school.get("district"), 80), _txt(school.get("district_code"), 20),
            _txt(school.get("state"), 60), _txt(school.get("zipcode"), 10), _txt(school.get("country"), 2) or "IN",
            ngo_id, _txt(school.get("distribution_host_id"), 80), _txt(school.get("status"), 20).upper() or "ACTIVE",
            bool(school.get("udise_fixed")) or len(re.sub(r"\D", "", str(school.get("udise") or ""))) == 10,
        ),
    )
    return udise


def _assign(cur, laptop_id: str, udise: str, at: str | None, by: str) -> None:
    """Make `udise` the laptop's current school from time `at`, closing the previous assignment."""
    cur.execute("SELECT udise, assigned_at FROM laptop_assignments WHERE laptop_id = %s AND ended_at IS NULL",
                (laptop_id,))
    row = cur.fetchone()
    if row and row[0] == udise:
        return
    when = at or None
    if row:
        cur.execute(
            "UPDATE laptop_assignments SET ended_at = GREATEST(COALESCE(%s::timestamptz, now()), assigned_at) "
            "WHERE laptop_id = %s AND ended_at IS NULL",
            (when, laptop_id),
        )
    cur.execute(
        "INSERT INTO laptop_assignments (laptop_id, udise, assigned_at, assigned_by) "
        "VALUES (%s, %s, GREATEST(COALESCE(%s::timestamptz, now()), COALESCE(%s::timestamptz, '-infinity')), %s)",
        (laptop_id, udise, when, row[1] if row else None, by[:20]),
    )


def _school_or_none(cur, value: Any) -> str | None:
    """A UDISE we can link to, or None if it is empty or that school has not arrived yet."""
    udise = _udise(value)
    if not udise:
        return None
    cur.execute("SELECT 1 FROM schools WHERE udise = %s", (udise,))
    return udise if cur.fetchone() else None


def _student_school(cur, laptop_id: str, student_id: str, p: dict[str, Any]) -> str | None:
    """The school an activity counts for: the one the laptop tagged it with, else the child's school
    (filled in later by _link_unschooled if neither is known yet)."""
    return _school_or_none(cur, p.get("udise"))


def _int(value: Any, default: int | None = 0) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _save_student(cur, laptop_id: str, student_id: str, p: dict[str, Any], at: str) -> None:
    cur.execute(
        """INSERT INTO students (laptop_id, student_id, udise, name, avatar, cls, lang, experience, archived,
                                 created_at, updated_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(NULLIF(%s, '')::timestamptz, %s::timestamptz), now())
           ON CONFLICT (laptop_id, student_id) DO UPDATE SET
             udise = COALESCE(EXCLUDED.udise, students.udise), name = EXCLUDED.name,
             avatar = COALESCE(NULLIF(EXCLUDED.avatar, ''), students.avatar),
             cls = COALESCE(EXCLUDED.cls, students.cls), lang = COALESCE(NULLIF(EXCLUDED.lang, ''), students.lang),
             experience = COALESCE(NULLIF(EXCLUDED.experience, ''), students.experience),
             archived = EXCLUDED.archived, updated_at = now(),
             created_at = LEAST(students.created_at, EXCLUDED.created_at)""",
        (laptop_id, student_id, _school_or_none(cur, p.get("udise")), _txt(p.get("name"), 30),
         _txt(p.get("avatar"), 16), _int(p.get("cls"), None) or None, _txt(p.get("lang"), 5),
         _txt(p.get("experience"), 20), bool(p.get("archived")), _txt(p.get("created_at"), 40), at),
    )


def _ensure_student(cur, laptop_id: str, student_id: str, p: dict[str, Any], at: str) -> None:
    """Activity can arrive for a child whose profile went up in an older batch format; keep the link."""
    cur.execute(
        "INSERT INTO students (laptop_id, student_id, udise, created_at) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT DO NOTHING", (laptop_id, student_id, _school_or_none(cur, p.get("udise")), at))


def _save_session(cur, laptop_id: str, student_id: str, p: dict[str, Any], at: str) -> None:
    session_id = _int(p.get("session_id"), None)
    if session_id is None or (p.get("action") and p.get("action") != "end"):
        return  # older laptops also sent a "start" event: the "end" one has everything
    dur = max(0, _int(p.get("duration_s")) or 0)
    ended = _txt(p.get("ended_at"), 40) or at
    started = _txt(p.get("started_at"), 40)
    _ensure_student(cur, laptop_id, student_id, p, at)
    cur.execute(
        """INSERT INTO learning_sessions (laptop_id, session_id, student_id, udise, started_at, ended_at, duration_s)
           VALUES (%s, %s, %s, %s, COALESCE(NULLIF(%s, '')::timestamptz, %s::timestamptz - make_interval(secs => %s)),
                   %s::timestamptz, %s)
           ON CONFLICT (laptop_id, session_id) DO UPDATE SET
             ended_at = EXCLUDED.ended_at, duration_s = EXCLUDED.duration_s,
             udise = COALESCE(learning_sessions.udise, EXCLUDED.udise)""",
        (laptop_id, session_id, student_id, _student_school(cur, laptop_id, student_id, p),
         started, ended, dur, ended, dur),
    )


def _save_attempt(cur, laptop_id: str, student_id: str, p: dict[str, Any], at: str, event_id: int) -> None:
    lesson_id = _txt(p.get("lesson_id"), 40)
    if not lesson_id:
        return
    _ensure_student(cur, laptop_id, student_id, p, at)
    cur.execute(
        """INSERT INTO lesson_attempts (laptop_id, attempt_id, student_id, udise, lesson_id, passed, stars,
                                        mistakes, placed, attempted_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(NULLIF(%s, '')::timestamptz, %s::timestamptz))
           ON CONFLICT (laptop_id, attempt_id) DO NOTHING""",
        (laptop_id, _int(p.get("attempt_id"), None) or -event_id, student_id,
         _student_school(cur, laptop_id, student_id, p), lesson_id, bool(p.get("passed")),
         max(0, min(3, _int(p.get("stars")) or 0)), max(0, min(999, _int(p.get("mistakes")) or 0)),
         bool(p.get("placed")), _txt(p.get("at"), 40), at),
    )


def _link_unschooled(cur, laptop_id: str) -> None:
    """Rows that arrived before the laptop's school did belong to the laptop's first school."""
    cur.execute(
        "UPDATE students SET udise = (SELECT a.udise FROM laptop_assignments a WHERE a.laptop_id = %s "
        "ORDER BY a.assigned_at LIMIT 1) WHERE laptop_id = %s AND udise IS NULL", (laptop_id, laptop_id))
    for table in ("learning_sessions", "lesson_attempts"):
        cur.execute(
            f"UPDATE {table} t SET udise = st.udise FROM students st WHERE t.laptop_id = %s AND t.udise IS NULL "
            "AND st.laptop_id = t.laptop_id AND st.student_id = t.student_id AND st.udise IS NOT NULL", (laptop_id,))


@app.post("/sync")
def ingest_sync(
    batch: SyncBatchIn,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Store what matters from a laptop's batch: school, laptop, children, sessions, lesson attempts.
    Voice turns and ratings from older laptops are acknowledged and dropped."""
    _check_auth(authorization)

    dev = batch.device or {}
    school = dict(batch.school_details or {})
    if not school and batch.udise:  # older laptops send flat fields only
        school = {"udise": batch.udise, "school_id": batch.school_id, "name": batch.school, "city": batch.city,
                  "district": batch.district, "state": batch.state, "partner_name": batch.partner_name}
    accepted = 0
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO laptops (laptop_id, serial_number, mac_address, manufacturer, model, ram_gb,
                                     app_version, last_seen_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, now())
                ON CONFLICT (laptop_id) DO UPDATE SET
                  serial_number = COALESCE(NULLIF(EXCLUDED.serial_number, ''), laptops.serial_number),
                  mac_address = COALESCE(NULLIF(EXCLUDED.mac_address, ''), laptops.mac_address),
                  manufacturer = COALESCE(NULLIF(EXCLUDED.manufacturer, ''), laptops.manufacturer),
                  model = COALESCE(NULLIF(EXCLUDED.model, ''), laptops.model),
                  ram_gb = COALESCE(EXCLUDED.ram_gb, laptops.ram_gb),
                  app_version = COALESCE(NULLIF(EXCLUDED.app_version, ''), laptops.app_version),
                  last_seen_at = now()
                """,
                (
                    batch.laptop_id,
                    _txt(dev.get("serial_number"), 64), _txt(dev.get("mac_address"), 17),
                    _txt(dev.get("manufacturer"), 60), _txt(dev.get("model"), 80),
                    dev.get("ram_gb") if isinstance(dev.get("ram_gb"), (int, float)) else None,
                    batch.app_version,
                ),
            )
            # School first, so this batch's children and lessons can link to it.
            current = _upsert_school(cur, school) if school else ""
            for ev in sorted(batch.events, key=lambda e: e.id):
                if ev.kind not in ALLOWED_KINDS:
                    continue
                cur.execute(
                    "INSERT INTO received_events (laptop_id, local_event_id) VALUES (%s, %s) "
                    "ON CONFLICT DO NOTHING RETURNING received_at", (batch.laptop_id, int(ev.id)))
                accepted += 1
                if cur.fetchone() is None:
                    continue  # already applied from an earlier upload
                p = ev.payload or {}
                at = _txt(ev.created_at, 40)
                cur.execute("SELECT COALESCE(NULLIF(%s, '')::timestamptz, now())", (at,))
                at = cur.fetchone()[0].isoformat()
                student_id = _txt(p.get("student_id"), 40)
                if ev.kind == "school_setup":
                    snap = p.get("school") if isinstance(p.get("school"), dict) else p
                    udise = _upsert_school(cur, snap)
                    if udise:
                        _assign(cur, batch.laptop_id, udise, at, str(p.get("assigned_by") or "installer"))
                elif ev.kind == "school":  # details of a school the laptop belonged to (no move)
                    _upsert_school(cur, p.get("school") if isinstance(p.get("school"), dict) else p)
                elif ev.kind == "history":
                    # The laptop is about to send every attempt with its real id: copies kept from the old
                    # upload format (negative ids) would count twice.
                    cur.execute("DELETE FROM lesson_attempts WHERE laptop_id = %s AND attempt_id < 0", (batch.laptop_id,))
                elif not student_id:
                    continue
                elif ev.kind == "student_profile":
                    _save_student(cur, batch.laptop_id, student_id, p, at)
                elif ev.kind == "session":
                    _save_session(cur, batch.laptop_id, student_id, p, at)
                elif ev.kind == "attempt":
                    _save_attempt(cur, batch.laptop_id, student_id, p, at, int(ev.id))
                # "turn" and "rating": not kept
            if current:
                cur.execute("SELECT 1 FROM laptop_assignments WHERE laptop_id = %s LIMIT 1", (batch.laptop_id,))
                if cur.fetchone() is None:  # registered before assignments existed
                    _assign(cur, batch.laptop_id, current, None, "sync")
            _link_unschooled(cur, batch.laptop_id)
        conn.commit()
    return {"ok": True, "received": accepted}


@app.get("/stats")
def stats(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _check_read(authorization)
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM pilot_summary")
            row = cur.fetchone()
            cols = [d.name for d in cur.description]
    return dict(zip(cols, row)) if row else {}


@app.get("/schools")
def schools_summary(authorization: str | None = Header(default=None)) -> list[dict[str, Any]]:
    """Per-school usage (school_summary view)."""
    _check_read(authorization)
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM school_summary ORDER BY last_activity_at DESC NULLS LAST")
            cols = [d.name for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]


@app.get("/daily")
def daily(udise: str = "", days: int = 30, authorization: str | None = Header(default=None)) -> list[dict[str, Any]]:
    """Day-by-day use per school (or one school with ?udise=) for the last `days` days."""
    _check_read(authorization)
    sql = "SELECT * FROM daily_school_usage WHERE day >= (now() AT TIME ZONE 'Asia/Kolkata')::date - %s"
    args: list[Any] = [max(1, min(int(days), 366))]
    if udise:
        sql += " AND udise = %s"
        args.append(_udise(udise))
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql + " ORDER BY day DESC, school", args)
            cols = [d.name for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]


@app.get("/schools/{udise}/students")
def school_students(udise: str, authorization: str | None = Header(default=None)) -> list[dict[str, Any]]:
    """Each child of one school: avatar, class, how often they used Pragati, lessons done."""
    _check_read(authorization)
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM student_summary WHERE udise = %s ORDER BY last_session_at DESC NULLS LAST",
                        (_udise(udise),))
            cols = [d.name for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]


# ---------------------------------------------------------------- one report
IST = timezone(timedelta(hours=5, minutes=30))


def _out(v: Any) -> Any:
    """JSON-friendly: India time as 2026-12-10T12:29:00+05:30, numbers as numbers."""
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).astimezone(IST).isoformat(timespec="seconds")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (bytes, memoryview)):  # a database that is not UTF-8 hands text back as bytes
        return bytes(v).decode("utf-8", "replace")
    if isinstance(v, list):
        return [_out(x) for x in v]
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def _rows(cur, sql: str, args: list[Any]) -> list[dict[str, Any]]:
    cur.execute(sql, args)
    cols = [d.name for d in cur.description]
    return [{c: _out(v) for c, v in zip(cols, r)} for r in cur.fetchall()]


def _since(value: str) -> datetime | None:
    if not value:
        return None
    v = value.strip().replace("Z", "+00:00")
    if "T" in v and " " in v:  # a "+" in a URL arrives as a space: 2026-12-10T09:00:00 05:30
        v = v.replace(" ", "+")
    try:
        t = datetime.fromisoformat(v)
    except ValueError:
        raise HTTPException(status_code=400, detail="since must look like 2026-12-10 or 2026-12-10T09:00:00+05:30")
    return t if t.tzinfo else t.replace(tzinfo=IST)


def _stage(lesson_ids: list[str] | None) -> int | None:
    """Furthest stage a child has finished a lesson in: l0_* -> 1, l8_* -> 9."""
    nums = [int(m.group(1)) for m in (re.match(r"l(\d+)_", x or "") for x in lesson_ids or []) if m]
    return max(nums) + 1 if nums else None


@app.get("/report")
def report(udise: str = "", days: int = 30, since: str = "", format: str = "json",
           authorization: str | None = Header(default=None)) -> Any:
    """Everything in one call: the whole pilot, then each school with its laptops, day-by-day use and children.

    ?udise=09123456789  one school only
    ?days=30            how many days of day-by-day rows (India time), 1-366
    ?since=2026-12-10   only schools with a laptop that synced at or after this time (new data)
    ?format=csv         one row per child, for Excel
    """
    _check_read(authorization)
    days = max(1, min(int(days), 366))
    after = _since(since)
    code = _udise(udise) if udise else ""
    with _connect() as conn, conn.cursor() as cur:
        laptops = _rows(cur, """
            SELECT d.udise, d.laptop_id, d.serial_number, d.manufacturer, d.model, d.ram_gb, d.app_version,
                   d.last_seen_at AS last_sync_at, d.assigned_at
            FROM laptop_directory d WHERE (%s = '' OR d.udise = %s) ORDER BY d.last_seen_at DESC""", [code, code])
        if after:
            fresh = {l["udise"] for l in laptops if l["last_sync_at"] and datetime.fromisoformat(l["last_sync_at"]) >= after}
        schools = _rows(cur, "SELECT * FROM school_summary WHERE (%s = '' OR udise = %s) ORDER BY last_activity_at DESC NULLS LAST",
                        [code, code])
        if after:
            schools = [s for s in schools if s["udise"] in fresh]
        wanted = [s["udise"] for s in schools]
        daily = _rows(cur, """
            SELECT day, udise, laptops_used, students_active, sessions, minutes, attempts, lessons_passed
            FROM daily_school_usage
            WHERE udise = ANY(%s::text[]) AND day >= (now() AT TIME ZONE 'Asia/Kolkata')::date - %s
            ORDER BY day DESC""", [wanted, days])
        students = _rows(cur, """
            SELECT ss.udise, ss.laptop_id, ss.student_id, ss.name, ss.avatar, ss.cls, ss.lang, ss.experience,
                   ss.created_at, ss.sessions, ss.minutes, ss.last_session_at, ss.lessons_done,
                   ss.lessons_already_known, ss.stars, ss.attempts,
                   (SELECT array_agg(p.lesson_id) FROM student_progress p
                     WHERE p.laptop_id = ss.laptop_id AND p.student_id = ss.student_id AND p.done) AS done_lessons
            FROM student_summary ss WHERE ss.udise = ANY(%s::text[])
            ORDER BY ss.last_session_at DESC NULLS LAST""", [wanted])
        child_days = _rows(cur, """
            SELECT laptop_id, student_id, day, sessions, minutes, attempts, lessons_passed, stars
            FROM daily_student_usage
            WHERE udise = ANY(%s::text[]) AND day >= (now() AT TIME ZONE 'Asia/Kolkata')::date - %s
            ORDER BY day DESC""", [wanted, days])
        unassigned = [] if code else _rows(cur, """
            SELECT laptop_id, serial_number, model, app_version, last_seen_at AS last_sync_at
            FROM laptop_directory WHERE udise IS NULL ORDER BY last_seen_at DESC""", [])

    for st in students:
        done = st.pop("done_lessons") or []
        st["stage"] = _stage(done)
        st["lessons_done_list"] = sorted(done)
        key = (st["laptop_id"], st["student_id"])
        st["daily"] = [{k: v for k, v in d.items() if k not in ("laptop_id", "student_id")}
                       for d in child_days if (d["laptop_id"], d["student_id"]) == key]

    if format.lower() == "csv":
        names = {s["udise"]: s["school"] for s in schools}
        cols = ["udise", "school", "laptop_id", "student_id", "name", "avatar", "cls", "lang", "experience",
                "created_at", "sessions", "minutes", "last_session_at", "stage", "lessons_done",
                "lessons_already_known", "stars", "attempts"]
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(cols)
        for st in students:
            w.writerow([names.get(st["udise"], "") if c == "school" else ("" if st.get(c) is None else st.get(c)) for c in cols])
        return Response(buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="pragati-report.csv"'})

    for s in schools:
        u = s["udise"]
        s["student_count"] = s.pop("students")
        s["last_sync_at"] = max((l["last_sync_at"] for l in laptops if l["udise"] == u and l["last_sync_at"]), default=None)
        s["laptops"] = [{k: v for k, v in l.items() if k != "udise"} for l in laptops if l["udise"] == u]
        s["daily"] = [{k: v for k, v in d.items() if k != "udise"} for d in daily if d["udise"] == u]
        s["students"] = [{k: v for k, v in st.items() if k != "udise"} for st in students if st["udise"] == u]

    total_days: dict[str, dict[str, Any]] = {}
    for d in daily:
        t = total_days.setdefault(d["day"], {"day": d["day"], "schools_active": 0, "students_active": 0,
                                             "sessions": 0, "minutes": 0, "lessons_passed": 0})
        t["schools_active"] += 1
        for k in ("students_active", "sessions", "minutes", "lessons_passed"):
            t[k] = round(t[k] + (d[k] or 0), 1)
    summary = {
        "schools": len(schools),
        "laptops": sum(len(s["laptops"]) for s in schools),
        "students": len(students),
        "active_last_7_days": sum(s["active_last_7_days"] or 0 for s in schools),
        "sessions": sum(s["sessions"] or 0 for s in schools),
        "minutes": round(sum(s["minutes"] or 0 for s in schools), 1),
        "lessons_done": sum(s["lessons_done"] or 0 for s in schools),
        "last_sync_at": max((s["last_sync_at"] for s in schools if s["last_sync_at"]), default=None),
    }
    return {
        "generated_at": _out(datetime.now(timezone.utc)),
        "timezone": "Asia/Kolkata",
        "filters": {"udise": code or None, "days": days, "since": _out(after) if after else None},
        "summary": summary,
        "daily": sorted(total_days.values(), key=lambda x: x["day"], reverse=True),
        "schools": schools,
        "unassigned_laptops": unassigned,
    }
