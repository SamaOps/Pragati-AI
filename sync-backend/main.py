"""Lightweight receiver for pseudonymous offline-sync batches from Pragati AI laptops.

Deployable on Render (connected to Supabase Postgres or Render Postgres) with zero EC2 setup.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import re
import threading
import time
import urllib.request
from collections import deque
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Any

import psycopg
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, BeforeValidator, Field

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
SYNC_TOKEN = os.environ.get("SYNC_TOKEN", "").strip()
# While the laptops' token is being changed: the token installed laptops already have. Both work until this is removed.
# A laptop that has registered its own key (see _check_laptop) keeps working after that too.
SYNC_TOKEN_OLD = os.environ.get("SYNC_TOKEN_OLD", "").strip()
# Reading reports (children's data, names) needs its own token, which never goes on a laptop. Until it is
# set on the server, the laptops' SYNC_TOKEN still works for reading (as before).
REPORT_TOKEN = os.environ.get("REPORT_TOKEN", "").strip()
# Dates from a laptop whose clock is wrong (flat CMOS battery: 2009; or set far ahead) would put a day's learning
# on the wrong day. Anything before this or in the future is corrected (see _clean_ts).
EARLIEST = datetime.fromisoformat(os.environ.get("EARLIEST_DATE", "2025-06-01")).replace(tzinfo=timezone.utc)
NEEDS_HELP_MIN = 2  # "call your teacher" this many times in the last 7 days -> Needs help on the dashboard
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
MISTRAL_API_KEY = os.environ.get("MISTRAL_API_KEY", "").strip()
ALLOWED_KINDS = {"attempt", "turn", "rating", "student_profile", "session", "school_setup", "school", "history",
                 "badge", "skill", "help", "survey", "day", "day_lock", "review", "typing", "question"}
MAX_BODY = 8_000_000  # bytes; a laptop's batch of 50 records is about 20 KB


def _cut(limit: int):
    """Text cut to `limit`, never refused: a long school or city name must not stop a laptop's uploads for ever."""
    return Annotated[str, BeforeValidator(lambda v: str("" if v is None else v)[:limit])]


class SyncEventIn(BaseModel):
    id: int
    kind: str
    payload: Any = Field(default_factory=dict)  # anything but a dict is kept in rejected_events
    created_at: Any = None


class SyncBatchIn(BaseModel):
    laptop_id: str = Field(min_length=1, max_length=120)
    school: _cut(200) = ""
    udise: _cut(40) = ""
    school_id: _cut(40) = ""
    city: _cut(80) = ""
    district: _cut(80) = ""
    state: _cut(80) = ""
    partner_name: _cut(120) = ""
    school_details: dict[str, Any] = Field(default_factory=dict)
    device: dict[str, Any] = Field(default_factory=dict)
    app_version: _cut(40) = ""
    update_status: dict[str, Any] | str = Field(default_factory=dict)
    events: list[SyncEventIn] = Field(default_factory=list, max_length=200)
    sent_at: _cut(40) = ""  # the laptop's clock when it sent this (newer laptops)


def _token_ok(authorization: str | None, token: str) -> bool:
    return bool(authorization) and hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode())


def _shared_ok(authorization: str | None) -> bool:
    """The laptops' shared token: the one in use, or the one being phased out."""
    return any(_token_ok(authorization, t) for t in (SYNC_TOKEN, SYNC_TOKEN_OLD) if t)


def _key_hash(key: str | None) -> str:
    """What the server keeps of a laptop's own key: only its SHA-256 (the key is 32 random bytes)."""
    key = (key or "").strip()
    return hashlib.sha256(key.encode("utf-8", "replace")).hexdigest() if 32 <= len(key) <= 200 else ""


def _check_laptop(authorization: str | None, laptop_id: str | None, laptop_key: str | None) -> None:
    """A laptop may use the shared token (every installed version does), or the key it made itself and registered at
    an earlier upload. So the shared token can be changed without cutting off laptops that have a key."""
    if not SYNC_TOKEN or _shared_ok(authorization):
        return
    given = _key_hash(laptop_key)
    if given and laptop_id:
        with _connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT key_hash FROM laptops WHERE laptop_id = %s", (_txt(laptop_id, 120),))
            row = cur.fetchone()
        if row and row[0] and hmac.compare_digest(row[0], given):
            return
    raise HTTPException(status_code=401, detail="unauthorized")


class _Limit:
    """At most `most` uses per `per` seconds for each name. In memory: one server process, forgotten on restart."""

    def __init__(self, most: int, per: float):
        self.most, self.per, self._seen, self._lock = most, per, {}, threading.Lock()

    def ok(self, name: str) -> bool:
        t = time.monotonic()
        with self._lock:
            if len(self._seen) > 20000:  # forget names not seen lately
                self._seen = {k: q for k, q in self._seen.items() if q and t - q[-1] < self.per}
            q = self._seen.setdefault(name, deque())
            while q and t - q[0] >= self.per:
                q.popleft()
            if len(q) >= self.most:
                return False
            q.append(t)
            return True


# Far above real use: a laptop that was offline for months sends 200 batches in a round, and a whole school shares one
# internet address. A laptop told to wait (429) keeps its records and sends them at its next round.
SYNC_LIMIT = _Limit(1000, 600)
SYNC_IP_LIMIT = _Limit(12000, 600)
ASK_IP_LIMIT = _Limit(240, 60)
ASK_ALL_LIMIT = _Limit(1200, 60)


def _ip(request: Request) -> str:
    """The caller's address (the server is behind Render's proxy)."""
    return (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else ""))[:64]


def _check_read(authorization: str | None) -> None:
    """The team reading reports: REPORT_TOKEN when it is set, else SYNC_TOKEN."""
    token = REPORT_TOKEN or SYNC_TOKEN
    if token and not _token_ok(authorization, token):
        raise HTTPException(status_code=401, detail="unauthorized")


def _team_ready() -> bool:
    """The review page works only with its own long secret, never the laptops' token."""
    return len(REPORT_TOKEN) >= 16 and REPORT_TOKEN not in (SYNC_TOKEN, SYNC_TOKEN_OLD)


def _check_team(authorization: str | None) -> None:
    """Children's questions and the answers every laptop will speak: the team only. This needs REPORT_TOKEN
    (never the laptops' SYNC_TOKEN, which is on every laptop), so nobody with a laptop can change what Didi says."""
    if not _team_ready():
        raise HTTPException(status_code=503, detail="REPORT_TOKEN is not set on the server (or is the same as SYNC_TOKEN). "
                                                    "Add a new secret REPORT_TOKEN in Render, Environment, then redeploy.")
    if not _token_ok(authorization, REPORT_TOKEN):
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


# No public /docs page: it lists every address of this server.
app = FastAPI(title="Pragati Sync Backend", version="1.0.0", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def _limit_size(request: Request, call_next):
    size = request.headers.get("content-length", "")
    if size.isdigit() and int(size) > MAX_BODY:
        return JSONResponse({"detail": "too large"}, status_code=413)
    return await call_next(request)


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "Pragati Sync Backend", "status": "ok", "health": "/health", "sync": "POST /sync",
            "report": "GET /report (Authorization: Bearer <REPORT_TOKEN>)", "analytics": "GET /analytics"}


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=400)
    lang: str = Field(default="hi", max_length=10)
    context: str = Field(default="", max_length=120)
    history: list[dict[str, str]] = Field(default_factory=list, max_length=6)  # last turns, oldest first
    level: int = Field(default=0, ge=0, le=12)  # the child's class (0 = not known)


def _ask_messages(body: "AskIn", system: str) -> list[dict[str, str]]:
    """System prompt, the last few turns (so "give an example" makes sense), then the question."""
    msgs = [{"role": "system", "content": system}]
    for h in body.history[-4:]:
        role, content = str(h.get("role", "")), str(h.get("content", ""))[:300].strip()
        if role in ("user", "assistant") and content:
            msgs.append({"role": role, "content": content})
    msgs.append({"role": "user", "content": body.question})
    return msgs


# Her name in the answers and on the team's pages (the app has its own copy in ui/js/brand.js).
DIDI_NAME = os.environ.get("DIDI_NAME", "Sama Didi")

_DIDI_PROMPT = (
    "You are " + DIDI_NAME + ", a warm, patient elder sister and computer teacher for school students (classes 1-12) in India. "
    "Answer the student's question truthfully and simply in {language} (everyday spoken Hindi if Hindi, simple clear English if English). "
    "Write 2 to 3 short sentences, each under 15 words. Use plain text only: no emojis, no markdown, no asterisks, no bullet points. "
    "Never ask for or share personal details, phone numbers, addresses, or passwords. "
    "The question often comes from speech recognition, so words may be misheard (for example 'पाइट' may mean Paint): "
    "use the earlier conversation to guess what the student meant. If a short question follows an answer "
    "(like 'example do' or 'aur batao'), it is about that answer."
)


def _call_groq(messages: list[dict[str, str]]) -> tuple[str, str]:
    last_err = None
    for model in ("openai/gpt-oss-20b", "qwen/qwen3.8-27b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": 450,
            "temperature": 0.4,
        }
        if "gpt-oss" in model:
            payload["reasoning_effort"] = "low"
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {GROQ_API_KEY}", "User-Agent": "PragatiAI/1.0"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=12.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = str(data["choices"][0]["message"].get("content") or "").strip()
            if not text:
                raise ValueError(f"{model}: empty content")
            return text, f"groq:{model}"
        except Exception as e:  # noqa: BLE001
            last_err = e
    raise last_err


def _call_gemini(messages: list[dict[str, str]]) -> str:
    system = messages[0]["content"]
    contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in messages[1:]]
    body = json.dumps({
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": 160, "temperature": 0.4},
    }).encode("utf-8")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=12.0) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return str(data["candidates"][0]["content"]["parts"][0]["text"]).strip()


def _call_mistral(messages: list[dict[str, str]]) -> str:
    body = json.dumps({
        "model": "mistral-small-latest",
        "messages": messages,
        "max_tokens": 160,
        "temperature": 0.4,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.mistral.ai/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {MISTRAL_API_KEY}", "User-Agent": "PragatiAI/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=12.0) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return str(data["choices"][0]["message"]["content"]).strip()


@app.post("/ask")
def ask_ai(body: AskIn, request: Request, authorization: str | None = Header(default=None),
           x_laptop_id: str | None = Header(default=None), x_laptop_key: str | None = Header(default=None)) -> dict[str, Any]:
    """Free lightweight online AI fallback (Groq / Mistral / Gemini) for laptops without a local GGUF model."""
    _check_laptop(authorization, x_laptop_id, x_laptop_key)
    if not (ASK_IP_LIMIT.ok(_ip(request)) and ASK_ALL_LIMIT.ok("all")):
        return {"ok": False, "error": "busy"}  # the laptop then answers offline, as without internet
    language = "Hindi" if body.lang == "hi" else "English"
    system = _DIDI_PROMPT.format(language=language)
    if body.level:
        system += f" The student is in class {body.level}: explain at that level, simpler for younger classes."
    messages = _ask_messages(body, system)
    errors = []
    for name, key, fn, model in (
        ("groq", GROQ_API_KEY, _call_groq, ""),
        ("mistral", MISTRAL_API_KEY, _call_mistral, "mistral:mistral-small-latest"),
        ("gemini", GEMINI_API_KEY, _call_gemini, "gemini:2.5-flash"),
    ):
        if not key:
            continue
        try:
            res = fn(messages)
            text, used_model = res if isinstance(res, tuple) else (res, model)
            if not str(text).strip():
                raise ValueError("empty response")
            return {"ok": True, "text": text, "model": used_model}
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {e}")
    return {"ok": False, "error": "; ".join(errors) or "no online AI key configured"}


def _page(name: str) -> HTMLResponse:
    """One of the team's pages, with Didi's name filled in."""
    with open(os.path.join(os.path.dirname(__file__), name), encoding="utf-8") as f:
        return HTMLResponse(f.read().replace("{didi_name}", DIDI_NAME), headers={"Cache-Control": "no-store"})


@app.get("/analytics")
@app.get("/dashboard")
def analytics_page() -> HTMLResponse:
    """Serve the live pilot analytics dashboard (reads /report with the team's token)."""
    return _page("analytics.html")


class AnswerIn(BaseModel):
    key: str
    questions: list[str] = []
    hi: str = ""
    en: str = ""
    merge_keys: list[str] = []  # other question groups this answer also covers


class KeysIn(BaseModel):
    keys: list[str]


def _answer_items(cur) -> tuple[str, list[dict[str, Any]]]:
    cur.execute("SELECT COUNT(*), COALESCE(EXTRACT(EPOCH FROM MAX(updated_at)), 0) FROM didi_answers")
    n, t = cur.fetchone()
    version = f"{int(n)}-{int(t)}"
    cur.execute("SELECT id, key, questions, answer_hi, answer_en FROM didi_answers WHERE status = 'approved' ORDER BY id")
    items = []
    for aid, key, questions, hi, en in cur.fetchall():
        if not (hi or en):
            continue
        items.append({"id": aid, "key": key, "q": list(questions or [])[:12], "a": {"hi": hi or en, "en": en or hi}})
    return version, items


@app.get("/answers")
def approved_answers(since: str = "", authorization: str | None = Header(default=None),
                     x_laptop_id: str | None = Header(default=None),
                     x_laptop_key: str | None = Header(default=None)) -> dict[str, Any]:
    """Laptops download the team's approved answers (works with the laptops' sync token)."""
    _check_laptop(authorization, x_laptop_id, x_laptop_key)
    with _connect() as conn, conn.cursor() as cur:
        version, items = _answer_items(cur)
    if since and since == version:
        return {"unchanged": True, "version": version}
    return {"version": version, "items": items}


def _syllabus_text() -> tuple[str, str]:
    """(version, file text) of the computer syllabus: syllabus.json next to this file, else the app's own copy."""
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, "syllabus.json"),
                 os.path.join(here, "..", "pragya-app", "ui", "content", "syllabus.json")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
            return str(json.loads(text)["version"]), text
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return "", ""


def _lesson_titles() -> dict[str, str]:
    """Names of the class lessons for the reports: {"k9_memory_units": "Class 9 · Units of memory"}."""
    try:
        data = json.loads(_syllabus_text()[1])
        out = {}
        for c in data["classes"]:
            for u in c["units"]:
                out[u["id"] + "_test"] = f"Class {c['cls']} · {u['title']['en']} test"
                for k in u["cards"]:
                    out[k["id"]] = f"Class {c['cls']} · {k['title']['en']}"
        return out
    except (ValueError, KeyError, TypeError, HTTPException):
        return {}


@app.get("/syllabus")
def syllabus(since: str = "", authorization: str | None = Header(default=None),
             x_laptop_id: str | None = Header(default=None), x_laptop_key: str | None = Header(default=None)) -> Response:
    """Laptops download the Class 5-12 computer syllabus when the server has another version. The laptop checks
    the file and only keeps a newer one."""
    _check_laptop(authorization, x_laptop_id, x_laptop_key)
    version, text = _syllabus_text()
    if not text or since == version:
        text = json.dumps({"unchanged": True, "version": version})
    return Response(content=text, media_type="application/json")


@app.get("/questions")
def list_questions(status: str = "new", limit: int = 200, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """The team's review list: most-asked questions first, with the AI's reply as a starting point."""
    _check_team(authorization)
    status = status if status in ("new", "answered", "ignored") else "new"
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT key, question, lang, variants, asked, jsonb_array_length(laptops), classes, last_source, ai_answer, "
            "first_seen, last_seen FROM didi_questions WHERE status = %s ORDER BY asked DESC, last_seen DESC LIMIT %s",
            (status, max(1, min(1000, int(limit)))))
        cols = ["key", "question", "lang", "variants", "asked", "laptops", "classes", "source", "ai_answer", "first_seen", "last_seen"]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        cur.execute("SELECT status, COUNT(*) FROM didi_questions GROUP BY status")
        counts = dict(cur.fetchall())
        _, answers = _answer_items(cur)
    for r in rows:
        for k in ("first_seen", "last_seen"):
            r[k] = r[k].isoformat() if r[k] else None
    return {"questions": rows, "counts": counts, "answers": answers}


@app.post("/answers")
def approve_answer(body: AnswerIn, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Approve (or correct) an answer. Every laptop gets it at its next sync."""
    _check_team(authorization)
    key = _txt(body.key, 200)
    hi, en = _txt(body.hi.strip(), 800), _txt(body.en.strip(), 800)
    if len(key) < 3 or not (hi or en):
        raise HTTPException(status_code=400, detail="key and an answer are needed")
    keys = [key] + [_txt(k, 200) for k in body.merge_keys[:20] if k]
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT question, variants FROM didi_questions WHERE key = ANY(%s)", (keys,))
            qs = [q for q in (_txt(x, 200) for x in body.questions) if q]
            for question, variants in cur.fetchall():
                qs += [question] + list(variants or [])
            qs = list(dict.fromkeys(q for q in qs if q))[:12]
            cur.execute(
                "INSERT INTO didi_answers (key, questions, answer_hi, answer_en, status, updated_at) "
                "VALUES (%s, %s::jsonb, %s, %s, 'approved', now()) ON CONFLICT (key) DO UPDATE SET "
                "questions = EXCLUDED.questions, answer_hi = EXCLUDED.answer_hi, answer_en = EXCLUDED.answer_en, "
                "status = 'approved', updated_at = now()",
                (key, json.dumps(qs, ensure_ascii=False), hi, en))
            cur.execute("UPDATE didi_questions SET status = 'answered' WHERE key = ANY(%s)", (keys,))
        conn.commit()
    return {"ok": True, "questions": qs}


@app.post("/answers/remove")
def remove_answer(body: KeysIn, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _check_team(authorization)
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE didi_answers SET status = 'removed', updated_at = now() WHERE key = ANY(%s)", (body.keys[:100],))
            cur.execute("UPDATE didi_questions SET status = 'new' WHERE key = ANY(%s)", (body.keys[:100],))
        conn.commit()
    return {"ok": True}


@app.post("/questions/ignore")
def ignore_questions(body: KeysIn, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Not a real question (noise, a name, a joke): hide it from the review list."""
    _check_team(authorization)
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE didi_questions SET status = 'ignored' WHERE key = ANY(%s)", (body.keys[:200],))
        conn.commit()
    return {"ok": True}


@app.get("/review")
def review_page() -> HTMLResponse:
    """The team's page to answer children's questions (needs the report token to load data)."""
    return _page("questions.html")


@app.get("/health")
def health() -> dict[str, str]:
    # Says only whether things are set up, never a secret: so the team can check a deploy from anywhere.
    return {"status": "ok", "review": "ready" if _team_ready() else "needs REPORT_TOKEN",
            "upload_token": "set" if SYNC_TOKEN else "missing"}


def _txt(value: Any, limit: int = 120) -> str:
    return re.sub(r"[\s\x00]+", " ", str(value or "")).strip()[:limit]  # Postgres text cannot hold \x00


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
                                        mistakes, placed, attempted_at, wpm, accuracy, helped)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(NULLIF(%s, '')::timestamptz, %s::timestamptz), %s, %s, %s)
           ON CONFLICT (laptop_id, attempt_id) DO NOTHING""",
        (laptop_id, _int(p.get("attempt_id"), None) or -event_id, student_id,
         _student_school(cur, laptop_id, student_id, p), lesson_id, bool(p.get("passed")),
         max(0, min(3, _int(p.get("stars")) or 0)), max(0, min(999, _int(p.get("mistakes")) or 0)),
         bool(p.get("placed")), _txt(p.get("at"), 40), at, _real(p.get("wpm"), 0, 300), _real(p.get("accuracy"), 0, 100),
         bool(p["helped"]) if p.get("helped") is not None else None),
    )


# Lessons in levels 0-5 (Stage 1: laptop confidence), from pragya-app/ui/content/curriculum.json.
STAGE1_LESSONS = int(os.environ.get("STAGE1_LESSONS", "32"))


def _learning_measures(students: list[dict[str, Any]]) -> dict[str, Any]:
    """The concept note's "how we will know it works", from the children in this report."""
    now = datetime.now(timezone.utc)

    def age_days(st):
        try:
            return (now - datetime.fromisoformat(str(st["created_at"]))).days
        except (TypeError, ValueError):
            return -1

    def active_after(st, weeks):  # still learning `weeks` weeks after they started
        try:
            return (datetime.fromisoformat(str(st["last_session_at"])) - datetime.fromisoformat(str(st["created_at"]))).days >= 7 * weeks
        except (TypeError, ValueError):
            return False

    def pct(part, whole):
        return round(100 * part / whole) if whole else None

    typed = [st["typing"] for st in students if (st.get("typing") or {}).get("typing_runs")]
    gains = [t["latest_wpm"] - t["first_wpm"] for t in typed if (t.get("typing_runs") or 0) >= 2]
    old4 = [st for st in students if age_days(st) >= 28]
    old8 = [st for st in students if age_days(st) >= 56]
    conf = [st["confidence"] for st in students if st.get("confidence")]
    both = [c for c in conf if "start" in c and ("week4" in c or "week8" in c)]
    return {
        "laptop_basics_pct": pct(sum(1 for st in students if (st.get("stage") or 0) >= 6), len(students)),  # reached level 6 (tools)
        "stage1_done_pct": pct(sum(1 for st in students if st.get("stage1_done")), len(students)),
        "stage1_independent_pct": pct(sum(1 for st in students if st.get("stage1_alone")), len(students)),
        "typing_daily_children": sum(1 for st in students if st.get("typing_days")),  # did a (nearly) full 15-minute day
        "capstone_built": sum(1 for st in students if "built" in (st.get("capstone") or [])),
        "capstone_presented": sum(1 for st in students if "presented" in (st.get("capstone") or [])),
        "typing_children": len(typed),
        "typing_avg_wpm": round(sum(t["latest_wpm"] for t in typed) / len(typed), 1) if typed else None,
        "typing_avg_gain_wpm": round(sum(gains) / len(gains), 1) if gains else None,
        "retention_4w_pct": pct(sum(1 for st in old4 if active_after(st, 4)), len(old4)),
        "retention_8w_pct": pct(sum(1 for st in old8 if active_after(st, 8)), len(old8)),
        "confidence_start_avg": round(sum(c["start"] for c in conf if "start" in c) / max(1, sum(1 for c in conf if "start" in c)), 2) if conf else None,
        "confidence_gain_avg": round(sum((c.get("week8") or c.get("week4")) - c["start"] for c in both) / len(both), 2) if both else None,
        "children_needing_teacher": sum(1 for st in students if st.get("needs_help")),
    }


def _real(v: Any, lo: float, hi: float) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(min(max(f, lo), hi), 2) if f == f else None


def _save_didi(cur, kind: str, laptop_id: str, student_id: str, p: dict[str, Any], at: str, event_id: int) -> None:
    """Badges, skill scores, help when stuck, confidence surveys and day plans: one row per id, never twice."""
    when = _txt(p.get("at"), 40)
    ts = "COALESCE(NULLIF(%s, '')::timestamptz, %s::timestamptz)"
    if kind == "badge":
        cur.execute("INSERT INTO student_badges (laptop_id, student_id, badge_id, earned_at) "
                    f"VALUES (%s, %s, %s, {ts}) ON CONFLICT DO NOTHING",
                    (laptop_id, student_id, _txt(p.get("badge_id"), 30), when, at))
    elif kind == "skill":
        value = _real(p.get("value"), -1e6, 1e6)
        if value is None:
            return
        cur.execute("INSERT INTO skill_scores (laptop_id, score_id, student_id, skill, metric, value, lesson_id, scored_at) "
                    f"VALUES (%s, %s, %s, %s, %s, %s, %s, {ts}) ON CONFLICT DO NOTHING",
                    (laptop_id, _int(p.get("score_id"), None) or -event_id, student_id, _txt(p.get("skill"), 30),
                     _txt(p.get("metric"), 30), value, _txt(p.get("lesson_id"), 40) or None, when, at))
    elif kind == "typing":
        secs, chars = max(0, min(14400, _int(p.get("active_seconds")) or 0)), max(0, min(99999, _int(p.get("chars")) or 0))
        if secs < 5 or not chars:
            return
        tricky = {str(k)[:2]: int(v) for k, v in (p.get("tricky_keys") or {}).items() if isinstance(v, int) and 0 < v < 10000}
        cur.execute("INSERT INTO typing_sessions (laptop_id, session_id, student_id, source, level, active_seconds, lines, chars, "
                    "errors, wpm, accuracy, best_wpm, tricky_keys, typed_at) "
                    f"VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, {ts}) ON CONFLICT DO NOTHING",
                    (laptop_id, _int(p.get("session_id"), None) or -event_id, student_id, _txt(p.get("source"), 10) or "gym",
                     _txt(p.get("level"), 20) or None, secs, max(0, min(9999, _int(p.get("lines")) or 0)), chars,
                     max(0, min(chars, _int(p.get("errors")) or 0)), _real(p.get("wpm"), 0, 150), _real(p.get("accuracy"), 0, 100),
                     _real(p.get("best_wpm"), 0, 150), json.dumps(tricky), when, at))
    elif kind == "help":
        cur.execute("INSERT INTO help_events (laptop_id, help_id, student_id, lesson_id, step, kind, level, seconds, happened_at) "
                    f"VALUES (%s, %s, %s, %s, %s, %s, %s, %s, {ts}) ON CONFLICT DO NOTHING",
                    (laptop_id, _int(p.get("help_id"), None) or -event_id, student_id, _txt(p.get("lesson_id"), 40) or None,
                     max(0, min(999, _int(p.get("step")) or 0)), _txt(p.get("kind"), 20), max(0, min(9, _int(p.get("level")) or 0)),
                     max(0, min(86400, _int(p.get("seconds")) or 0)), when, at))
    elif kind == "survey":
        ans = {str(k)[:20]: v for k, v in (p.get("answers") or {}).items() if isinstance(v, int) and 1 <= v <= 3}
        wave = _txt(p.get("wave"), 10)
        if not ans or wave not in ("start", "week4", "week8"):
            return
        cur.execute("INSERT INTO confidence_surveys (laptop_id, student_id, wave, answers, score, answered_at) "
                    f"VALUES (%s, %s, %s, %s::jsonb, %s, {ts}) ON CONFLICT DO NOTHING",
                    (laptop_id, student_id, wave, json.dumps(ans), round(sum(ans.values()) / len(ans), 2), when, at))
    elif kind == "day":
        day = _txt(p.get("day"), 10)
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day or ""):
            return
        cur.execute("INSERT INTO day_plans (laptop_id, student_id, day, lessons, warmup, goal_next, closed_at) "
                    f"VALUES (%s, %s, %s, %s, %s, %s, {ts}) ON CONFLICT (laptop_id, student_id, day) DO UPDATE SET "
                    "lessons = EXCLUDED.lessons, goal_next = EXCLUDED.goal_next, closed_at = EXCLUDED.closed_at, "
                    "warmup = COALESCE(NULLIF(EXCLUDED.warmup, ''), day_plans.warmup)",
                    (laptop_id, student_id, day, max(0, min(99, _int(p.get("lessons")) or 0)), _txt(p.get("warmup"), 40),
                     _txt(p.get("goal_next"), 120), when, at))
    elif kind == "day_lock":  # the target fixed for a day (usually tomorrow); the newest one counts
        day, plan = _txt(p.get("day"), 10), p.get("plan")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day or "") or not isinstance(plan, dict):
            raise ValueError("not a day target")
        cur.execute("INSERT INTO day_plans (laptop_id, student_id, day, target, locked_at) "
                    f"VALUES (%s, %s, %s, %s::jsonb, {ts}) ON CONFLICT (laptop_id, student_id, day) DO UPDATE SET "
                    "target = EXCLUDED.target, locked_at = EXCLUDED.locked_at "
                    "WHERE day_plans.locked_at IS NULL OR day_plans.locked_at <= EXCLUDED.locked_at",
                    (laptop_id, student_id, day, _json(plan), when, at))


def _json(value: Any) -> str:
    """JSON text Postgres accepts (jsonb cannot hold \\u0000)."""
    return json.dumps(value).replace("\\u0000", "")


def _keep_rejected(cur, laptop_id: str, ev: SyncEventIn, reason: str) -> None:
    """A record that could not be saved is kept as it came, so nothing is lost: the laptop marks it as sent."""
    cur.execute("SELECT COUNT(*) FROM rejected_events WHERE laptop_id = %s", (laptop_id,))
    if cur.fetchone()[0] >= 5000:  # a broken or fake laptop cannot fill the database
        return
    cur.execute("INSERT INTO rejected_events (laptop_id, local_event_id, kind, payload, created_at, reason) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (laptop_id, str(ev.id)[:40], _txt(ev.kind, 40), json.dumps(ev.payload)[:20000], _txt(ev.created_at, 40), reason[:60]))


def _save_question(cur, laptop_id: str, p: dict[str, Any]) -> None:
    """A question the laptop's answer bank could not answer. Grouped by key (same words = same question)."""
    key, q = _txt(p.get("key"), 200), _txt(p.get("q"), 200)
    if len(key) < 3 or not q:
        return
    lang = "en" if p.get("lang") == "en" else "hi"
    cls = str(max(0, min(12, _int(p.get("cls")) or 0)))
    cur.execute(
        """
        INSERT INTO didi_questions (key, question, lang, variants, laptops, classes, last_source, ai_answer)
        VALUES (%s, %s, %s, jsonb_build_array(%s::text), jsonb_build_array(%s::text), jsonb_build_object(%s::text, 1), %s, %s)
        ON CONFLICT (key) DO UPDATE SET
          asked = didi_questions.asked + 1,
          last_seen = now(),
          last_source = EXCLUDED.last_source,
          ai_answer = CASE WHEN EXCLUDED.ai_answer <> '' THEN EXCLUDED.ai_answer ELSE didi_questions.ai_answer END,
          variants = CASE WHEN didi_questions.variants @> EXCLUDED.variants OR jsonb_array_length(didi_questions.variants) >= 8
                          THEN didi_questions.variants ELSE didi_questions.variants || EXCLUDED.variants END,
          laptops = CASE WHEN didi_questions.laptops @> EXCLUDED.laptops OR jsonb_array_length(didi_questions.laptops) >= 500
                         THEN didi_questions.laptops ELSE didi_questions.laptops || EXCLUDED.laptops END,
          classes = didi_questions.classes || jsonb_build_object(%s::text, COALESCE((didi_questions.classes ->> %s)::int, 0) + 1)
        """,
        (key, q, lang, q, laptop_id, cls, _txt(p.get("source"), 12), _txt(p.get("answer"), 600), cls, cls))


def _link_unschooled(cur, laptop_id: str) -> None:
    """Rows that arrived before the laptop's school did belong to the laptop's first school."""
    cur.execute(
        "UPDATE students SET udise = (SELECT a.udise FROM laptop_assignments a WHERE a.laptop_id = %s "
        "ORDER BY a.assigned_at LIMIT 1) WHERE laptop_id = %s AND udise IS NULL", (laptop_id, laptop_id))
    for table in ("learning_sessions", "lesson_attempts"):
        cur.execute(
            f"UPDATE {table} t SET udise = st.udise FROM students st WHERE t.laptop_id = %s AND t.udise IS NULL "
            "AND st.laptop_id = t.laptop_id AND st.student_id = t.student_id AND st.udise IS NOT NULL", (laptop_id,))


def _clock_skew(batch: SyncBatchIn) -> timedelta | None:
    """How far the laptop's clock is behind the server's (None when it is right or unknown)."""
    try:
        sent = datetime.fromisoformat(batch.sent_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    if sent.tzinfo is None:
        sent = sent.replace(tzinfo=timezone.utc)
    skew = datetime.now(timezone.utc) - sent
    return skew if abs(skew) > timedelta(minutes=5) else None


def _clean_ts(value: Any, skew: timedelta | None) -> str:
    """A laptop time that is real: as sent; else moved by the laptop's clock error; else '' (the caller then
    uses the time it was queued, or the time it arrived). Text that is not a date also gives ''."""
    text = _txt(value, 40)
    if not text:
        return ""
    try:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    latest = datetime.now(timezone.utc) + timedelta(minutes=10)
    for cand in (t, t + skew if skew else None):
        if cand is not None and EARLIEST <= cand <= latest:
            return cand.isoformat()
    return ""


TIME_KEYS = ("at", "started_at", "ended_at", "created_at")


def _save_event(cur, batch: SyncBatchIn, ev: SyncEventIn, current: str) -> None:
    """One record from a laptop, applied once (received_events remembers it)."""
    cur.execute(
        "INSERT INTO received_events (laptop_id, local_event_id) VALUES (%s, %s) "
        "ON CONFLICT DO NOTHING RETURNING received_at", (batch.laptop_id, int(ev.id)))
    if cur.fetchone() is None:
        return  # already applied from an earlier upload
    if ev.payload and not isinstance(ev.payload, dict):
        raise ValueError("payload is not an object")
    p = dict(ev.payload or {})
    skew = _clock_skew(batch)
    for k in TIME_KEYS:
        if k in p:
            p[k] = _clean_ts(p[k], skew)
    at = _clean_ts(ev.created_at, skew) or datetime.now(timezone.utc).isoformat()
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
    elif ev.kind == "review":  # the teacher's weekly review: about the group, not one child
        cur.execute("INSERT INTO mentor_reviews (laptop_id, review_id, udise, students, note, reviewed_at) "
                    "VALUES (%s, %s, %s, %s, %s, COALESCE(NULLIF(%s, '')::timestamptz, %s::timestamptz)) "
                    "ON CONFLICT DO NOTHING",
                    (batch.laptop_id, _int(p.get("review_id"), None) or -int(ev.id), _udise(p.get("udise") or "") or current or None,
                     max(0, min(500, _int(p.get("students")) or 0)), _txt(p.get("note"), 500), _txt(p.get("at"), 40), at))
    elif ev.kind == "question":  # Didi learns: no name, no student id (see _save_question)
        _save_question(cur, batch.laptop_id, p)
    elif not student_id:
        return
    elif ev.kind == "student_profile":
        _save_student(cur, batch.laptop_id, student_id, p, at)
    elif ev.kind == "session":
        _save_session(cur, batch.laptop_id, student_id, p, at)
    elif ev.kind == "attempt":
        _save_attempt(cur, batch.laptop_id, student_id, p, at, int(ev.id))
    elif ev.kind in ("badge", "skill", "help", "survey", "day", "day_lock", "typing"):
        _save_didi(cur, ev.kind, batch.laptop_id, student_id, p, at, int(ev.id))
    # "turn" and "rating": not kept


@app.post("/sync")
def ingest_sync(
    batch: SyncBatchIn,
    request: Request,
    authorization: str | None = Header(default=None),
    x_laptop_key: str | None = Header(default=None),
) -> dict[str, Any]:
    """Store what matters from a laptop's batch: school, laptop, children, sessions, lesson attempts.
    Voice turns and ratings from older laptops are acknowledged and dropped."""
    busy = HTTPException(status_code=429, detail="too many uploads, try again later", headers={"Retry-After": "300"})
    if not SYNC_IP_LIMIT.ok(_ip(request)):
        raise busy
    _check_laptop(authorization, batch.laptop_id, x_laptop_key)
    if not SYNC_LIMIT.ok(batch.laptop_id):
        raise busy

    dev = batch.device or {}
    school = dict(batch.school_details or {})
    if not school and batch.udise:  # older laptops send flat fields only
        school = {"udise": batch.udise, "school_id": batch.school_id, "name": batch.school, "city": batch.city,
                  "district": batch.district, "state": batch.state, "partner_name": batch.partner_name}
    accepted = skipped = 0
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO laptops (laptop_id, serial_number, mac_address, manufacturer, model, ram_gb,
                                     app_version, update_status, last_seen_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, now())
                ON CONFLICT (laptop_id) DO UPDATE SET
                  serial_number = COALESCE(NULLIF(EXCLUDED.serial_number, ''), laptops.serial_number),
                  mac_address = COALESCE(NULLIF(EXCLUDED.mac_address, ''), laptops.mac_address),
                  manufacturer = COALESCE(NULLIF(EXCLUDED.manufacturer, ''), laptops.manufacturer),
                  model = COALESCE(NULLIF(EXCLUDED.model, ''), laptops.model),
                  ram_gb = COALESCE(EXCLUDED.ram_gb, laptops.ram_gb),
                  app_version = COALESCE(NULLIF(EXCLUDED.app_version, ''), laptops.app_version),
                  update_status = CASE WHEN EXCLUDED.update_status <> '{}'::jsonb THEN EXCLUDED.update_status ELSE laptops.update_status END,
                  last_seen_at = now()
                """,
                (
                    batch.laptop_id,
                    _txt(dev.get("serial_number"), 64), _txt(dev.get("mac_address"), 17),
                    _txt(dev.get("manufacturer"), 60), _txt(dev.get("model"), 80),
                    dev.get("ram_gb") if isinstance(dev.get("ram_gb"), (int, float)) else None,
                    batch.app_version,
                    _json({"status": batch.update_status} if isinstance(batch.update_status, str) and batch.update_status else (batch.update_status if isinstance(batch.update_status, dict) else {})),
                ),
            )
            # The first key a laptop shows is its key. Another one later is not taken (it could be someone else's);
            # the upload still counts with the shared token, and the team can clear the key (POST /laptops/reset-key).
            key_hash = _key_hash(x_laptop_key)
            if key_hash:
                cur.execute("UPDATE laptops SET key_hash = %s WHERE laptop_id = %s AND key_hash = ''", (key_hash, batch.laptop_id))
            cur.execute("SELECT key_hash FROM laptops WHERE laptop_id = %s", (batch.laptop_id,))
            key_ok = bool(key_hash) and cur.fetchone()[0] == key_hash
            cur.execute("UPDATE laptops SET key_ok = %s WHERE laptop_id = %s AND key_ok IS DISTINCT FROM %s", (key_ok, batch.laptop_id, key_ok))
            # School first, so this batch's children and lessons can link to it.
            current = ""
            if school:
                try:
                    with conn.transaction():
                        current = _upsert_school(cur, school)
                except (psycopg.DataError, psycopg.IntegrityError) as e:
                    print(f"sync: {batch.laptop_id} school details not saved: {type(e).__name__}")
            for ev in sorted(batch.events, key=lambda e: e.id):
                if ev.kind not in ALLOWED_KINDS:  # from a newer app than this server: keep it, do not lose it
                    skipped += 1
                    _keep_rejected(cur, batch.laptop_id, ev, "unknown kind")
                    continue
                accepted += 1
                # A record that cannot be saved (a broken date, an impossible number) is put aside in rejected_events.
                # Without this the whole batch failed, the laptop sent it again for ever, and nothing after it arrived.
                # Trouble with the database itself still fails the batch: the laptop then sends it again.
                try:
                    with conn.transaction():
                        _save_event(cur, batch, ev, current)
                except (psycopg.DataError, psycopg.IntegrityError, ValueError, TypeError, AttributeError, KeyError, OverflowError) as e:
                    skipped += 1
                    _keep_rejected(cur, batch.laptop_id, ev, type(e).__name__)
                    print(f"sync: {batch.laptop_id} record {ev.id} ({ev.kind}) not saved: {type(e).__name__}")
            if current:
                cur.execute("SELECT 1 FROM laptop_assignments WHERE laptop_id = %s LIMIT 1", (batch.laptop_id,))
                if cur.fetchone() is None:  # registered before assignments existed
                    _assign(cur, batch.laptop_id, current, None, "sync")
            _link_unschooled(cur, batch.laptop_id)
        conn.commit()
    return {"ok": True, "received": accepted, "skipped": skipped, "latest_version": _latest_release_version(),
            "accepts": sorted(ALLOWED_KINDS)}


class LaptopIn(BaseModel):
    laptop_id: str = Field(min_length=1, max_length=120)


@app.post("/laptops/reset-key")
def reset_laptop_key(body: LaptopIn, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """The team: forget a laptop's key (its Windows or its data was set up again). It registers a new one at its next upload."""
    _check_team(authorization)
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE laptops SET key_hash = '', key_ok = false WHERE laptop_id = %s", (body.laptop_id,))
            n = cur.rowcount
        conn.commit()
    return {"ok": bool(n)}


@app.get("/problems")
def problems(limit: int = 200, authorization: str | None = Header(default=None)) -> list[dict[str, Any]]:
    """The team: records from laptops that could not be saved, newest first, as they came."""
    _check_team(authorization)
    with _connect() as conn, conn.cursor() as cur:
        return _rows(cur, "SELECT laptop_id, local_event_id, kind, payload, created_at, reason, received_at FROM rejected_events "
                          "ORDER BY received_at DESC LIMIT %s", [max(1, min(1000, int(limit)))])


_LATEST_CACHE: dict[str, Any] = {"ver": "", "at": 0.0}


def _latest_release_version() -> str:
    """Cached latest GitHub release tag (5-minute TTL) so laptops learn of updates right when syncing."""
    import time as _time
    import urllib.request as _req

    now_ts = _time.monotonic()
    if now_ts - _LATEST_CACHE["at"] < 300.0:
        return str(_LATEST_CACHE["ver"])
    repo = os.environ.get("GITHUB_RELEASE_REPO", "SamaOps/Pragati-AI").strip()
    if not repo:
        return ""
    try:
        r = _req.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                         headers={"Accept": "application/vnd.github+json", "User-Agent": "PragatiSync/1.0"})
        with _req.urlopen(r, timeout=2.0) as resp:
            tag = str(json.loads(resp.read().decode("utf-8")).get("tag_name") or "").lstrip("vV")
            _LATEST_CACHE["ver"] = tag
            _LATEST_CACHE["at"] = now_ts
    except Exception:
        _LATEST_CACHE["at"] = now_ts - 240.0  # retry in ~60s on failure without blocking /sync
    return str(_LATEST_CACHE["ver"])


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


def _cell(v: Any) -> Any:
    """A CSV cell Excel shows as text: a name typed as "=..." must not run as a formula."""
    if v is None:
        return ""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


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


def _parse_day(value: str, label: str) -> date | None:
    v = (value or "").strip()
    if not v:
        return None
    try:
        return date.fromisoformat(v)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{label} must look like YYYY-MM-DD")


def _merge_daily(daily: list[dict[str, Any]], *extra: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add new students / laptops set up to each school's day; a day with only those gets its own row."""
    rows = {(d["day"], d["udise"]): dict(d, new_students=0, laptops_setup=0) for d in daily}
    blank = {"laptops_used": 0, "students_active": 0, "sessions": 0, "minutes": 0, "attempts": 0, "lessons_passed": 0}
    for table in extra:
        for r in table:
            row = rows.setdefault((r["day"], r["udise"]),
                                  {"day": r["day"], "udise": r["udise"], **blank, "new_students": 0, "laptops_setup": 0})
            for k in ("new_students", "laptops_setup"):
                if k in r:
                    row[k] = r[k]
    return sorted(rows.values(), key=lambda d: d["day"], reverse=True)


@app.get("/report")
def report(udise: str = "", days: int = 30, from_date: str = "", to_date: str = "",
           since: str = "", format: str = "json",
           authorization: str | None = Header(default=None),
           response: Response = None) -> Any:
    """Everything in one call: the whole pilot, then each school with its laptops, day-by-day use and children.

    ?udise=09123456789  one school only (or ?udise=__unassigned__ for unassigned laptops)
    ?days=30            how many days of day-by-day rows (India time), 1-366
    ?from_date=...      start day YYYY-MM-DD (IST)
    ?to_date=...        end day YYYY-MM-DD (IST)
    ?since=2026-12-10   only schools with a laptop that synced at or after this time (new data)
    ?format=csv         one row per child, for Excel
    """
    _check_read(authorization)
    if response is not None:
        response.headers["Cache-Control"] = "no-store"
    days = max(1, min(int(days), 366))
    d_from = _parse_day(from_date, "from_date")
    d_to = _parse_day(to_date, "to_date")
    after = _since(since)
    only_unassigned = (udise or "").strip() == "__unassigned__"
    code = "" if only_unassigned else (_udise(udise) if udise else "")
    include_unassigned = only_unassigned or not code

    if d_from or d_to:
        day_cond = ""
        day_args: list[Any] = []
        if d_from:
            day_cond += " AND day >= %s"
            day_args.append(d_from)
        if d_to:
            day_cond += " AND day <= %s"
            day_args.append(d_to)
    else:
        day_cond = " AND day >= (now() AT TIME ZONE 'Asia/Kolkata')::date - %s"
        day_args = [days]

    with _connect() as conn, conn.cursor() as cur:
        laptops = _rows(cur, """
            SELECT d.udise, d.laptop_id, d.serial_number, d.manufacturer, d.model, d.ram_gb, d.app_version,
                   d.update_status, d.last_seen_at AS last_sync_at, d.assigned_at, d.own_key
            FROM laptop_directory d
            WHERE (%s = '' OR d.udise = %s) AND NOT %s
            ORDER BY d.last_seen_at DESC""", [code, code, only_unassigned])
        if after:
            fresh = {l["udise"] for l in laptops if l["last_sync_at"] and datetime.fromisoformat(l["last_sync_at"]) >= after}
        schools = [] if only_unassigned else _rows(
            cur, "SELECT * FROM school_summary WHERE (%s = '' OR udise = %s) ORDER BY last_activity_at DESC NULLS LAST",
            [code, code])
        if after:
            schools = [s for s in schools if s["udise"] in fresh]
        wanted = [s["udise"] for s in schools]
        school_filter = "(udise = ANY(%s::text[]) OR (%s AND udise IS NULL))"
        s_filter_s = "(s.udise = ANY(%s::text[]) OR (%s AND s.udise IS NULL))"
        s_filter_ss = "(ss.udise = ANY(%s::text[]) OR (%s AND ss.udise IS NULL))"

        daily = _rows(cur, f"""
            SELECT day, udise, laptops_used, students_active, sessions, minutes, attempts, lessons_passed
            FROM daily_school_usage
            WHERE {school_filter}{day_cond}
            ORDER BY day DESC""", [wanted, include_unassigned, *day_args])
        # Setup days count too: children whose profile was made, laptops given to a school (India time).
        new_kids = _rows(cur, f"""
            SELECT day, udise, COUNT(*) AS new_students FROM (
              SELECT (created_at AT TIME ZONE 'Asia/Kolkata')::date AS day, udise FROM students WHERE NOT archived) x
            WHERE {school_filter}{day_cond} GROUP BY 1, 2""", [wanted, include_unassigned, *day_args])
        setups = _rows(cur, f"""
            SELECT day, udise, COUNT(DISTINCT laptop_id) AS laptops_setup FROM (
              SELECT (assigned_at AT TIME ZONE 'Asia/Kolkata')::date AS day, udise, laptop_id FROM laptop_assignments) x
            WHERE {school_filter}{day_cond} GROUP BY 1, 2""", [wanted, include_unassigned, *day_args])
        daily = _merge_daily(daily, new_kids, setups)
        students = _rows(cur, f"""
            SELECT ss.udise, ss.laptop_id, ss.student_id, ss.name, ss.avatar, ss.cls, ss.lang, ss.experience,
                   ss.created_at, ss.sessions, ss.minutes, ss.last_session_at, ss.lessons_done,
                   ss.lessons_already_known, ss.stars, ss.attempts,
                   (SELECT array_agg(p.lesson_id) FROM student_progress p
                     WHERE p.laptop_id = ss.laptop_id AND p.student_id = ss.student_id AND p.done) AS done_lessons
            FROM student_summary ss WHERE {s_filter_ss}
            ORDER BY ss.last_session_at DESC NULLS LAST""", [wanted, include_unassigned])
        child_days = _rows(cur, f"""
            SELECT laptop_id, student_id, day, sessions, minutes, attempts, lessons_passed, stars
            FROM daily_student_usage
            WHERE {school_filter}{day_cond}
            ORDER BY day DESC""", [wanted, include_unassigned, *day_args])
        # Didi: typing, badges, help when stuck, confidence surveys, for every child shown.
        typing = _rows(cur, f"""
            SELECT k.laptop_id, k.student_id,
                   (array_agg(k.value ORDER BY k.scored_at, k.score_id))[1] AS first_wpm,
                   (array_agg(k.value ORDER BY k.scored_at DESC, k.score_id DESC))[1] AS latest_wpm,
                   MAX(k.value) AS best_wpm, COUNT(*) AS typing_runs
            FROM skill_scores k JOIN students s ON s.laptop_id = k.laptop_id AND s.student_id = k.student_id
            WHERE k.skill = 'typing' AND k.metric = 'wpm' AND {s_filter_s}
            GROUP BY 1, 2""", [wanted, include_unassigned])
        acc = _rows(cur, f"""
            SELECT k.laptop_id, k.student_id, (array_agg(k.value ORDER BY k.scored_at DESC, k.score_id DESC))[1] AS latest_accuracy
            FROM skill_scores k JOIN students s ON s.laptop_id = k.laptop_id AND s.student_id = k.student_id
            WHERE k.skill = 'typing' AND k.metric = 'accuracy' AND {s_filter_s} GROUP BY 1, 2""", [wanted, include_unassigned])
        badges = _rows(cur, f"""
            SELECT b.laptop_id, b.student_id, array_agg(b.badge_id ORDER BY b.earned_at) AS badges
            FROM student_badges b JOIN students s ON s.laptop_id = b.laptop_id AND s.student_id = b.student_id
            WHERE {s_filter_s} GROUP BY 1, 2""", [wanted, include_unassigned])
        helps = _rows(cur, f"""
            SELECT h.laptop_id, h.student_id, COUNT(*) AS hints,
                   COUNT(*) FILTER (WHERE h.kind = 'mentor') AS mentor_total,
                   COUNT(*) FILTER (WHERE h.kind = 'mentor' AND h.happened_at > now() - interval '7 days') AS needs_teacher,
                   (array_agg(h.lesson_id ORDER BY h.happened_at DESC) FILTER (WHERE h.kind = 'mentor'
                        AND h.happened_at > now() - interval '7 days'))[1] AS stuck_on
            FROM help_events h JOIN students s ON s.laptop_id = h.laptop_id AND s.student_id = h.student_id
            WHERE {s_filter_s} GROUP BY 1, 2""", [wanted, include_unassigned])
        alone = _rows(cur, f"""
            SELECT a.laptop_id, a.student_id,
                   COUNT(DISTINCT a.lesson_id) FILTER (WHERE a.passed AND NOT a.placed AND a.helped IS NOT NULL) AS lessons_tracked,
                   COUNT(DISTINCT a.lesson_id) FILTER (WHERE a.passed AND NOT a.placed AND a.helped = false) AS lessons_alone,
                   array_agg(DISTINCT a.lesson_id) FILTER (WHERE a.passed AND NOT a.placed AND a.helped = false) AS alone_ids
            FROM lesson_attempts a JOIN students s ON s.laptop_id = a.laptop_id AND s.student_id = a.student_id
            WHERE {s_filter_s} GROUP BY 1, 2""", [wanted, include_unassigned])
        capstones = _rows(cur, f"""
            SELECT k.laptop_id, k.student_id, array_agg(DISTINCT k.metric) AS capstone
            FROM skill_scores k JOIN students s ON s.laptop_id = k.laptop_id AND s.student_id = k.student_id
            WHERE k.skill = 'capstone' AND {s_filter_s} GROUP BY 1, 2""", [wanted, include_unassigned])
        typing_days = _rows(cur, f"""
            SELECT laptop_id, student_id, COUNT(*) AS typing_days FROM (
              SELECT k.laptop_id, k.student_id, (k.scored_at AT TIME ZONE 'Asia/Kolkata')::date AS d
              FROM skill_scores k JOIN students s ON s.laptop_id = k.laptop_id AND s.student_id = k.student_id
              WHERE k.skill = 'typing' AND k.metric = 'minutes' AND {s_filter_s}
              GROUP BY 1, 2, 3 HAVING SUM(k.value) >= 12) x GROUP BY 1, 2""", [wanted, include_unassigned])
        practice = _rows(cur, f"""
            SELECT t.laptop_id, t.student_id, COUNT(*) AS typing_sessions,
                   ROUND(SUM(t.active_seconds) / 60.0, 1) AS typing_minutes,
                   ROUND(SUM(t.active_seconds) FILTER (WHERE t.typed_at >= now() - interval '7 days') / 60.0, 1) AS typing_minutes_week,
                   (array_agg(t.wpm ORDER BY t.typed_at, t.session_id) FILTER (WHERE t.wpm IS NOT NULL))[1] AS ts_first_wpm,
                   (array_agg(t.wpm ORDER BY t.typed_at DESC, t.session_id DESC) FILTER (WHERE t.wpm IS NOT NULL))[1] AS ts_latest_wpm,
                   MAX(COALESCE(t.best_wpm, t.wpm)) AS ts_best_wpm,
                   (array_agg(t.accuracy ORDER BY t.typed_at DESC, t.session_id DESC) FILTER (WHERE t.accuracy IS NOT NULL))[1] AS ts_latest_accuracy
            FROM typing_sessions t JOIN students s ON s.laptop_id = t.laptop_id AND s.student_id = t.student_id
            WHERE {s_filter_s} GROUP BY 1, 2""", [wanted, include_unassigned])
        lesson_wpm = _rows(cur, f"""
            SELECT a.laptop_id, a.student_id,
                   (array_agg(a.wpm ORDER BY a.attempted_at, a.attempt_id) FILTER (WHERE a.wpm IS NOT NULL))[1] AS la_first_wpm,
                   (array_agg(a.wpm ORDER BY a.attempted_at DESC, a.attempt_id DESC) FILTER (WHERE a.wpm IS NOT NULL))[1] AS la_latest_wpm,
                   MAX(a.wpm) AS la_best_wpm,
                   (array_agg(a.accuracy ORDER BY a.attempted_at DESC, a.attempt_id DESC) FILTER (WHERE a.accuracy IS NOT NULL))[1] AS la_latest_accuracy,
                   COUNT(*) FILTER (WHERE a.wpm IS NOT NULL) AS la_runs
            FROM lesson_attempts a JOIN students s ON s.laptop_id = a.laptop_id AND s.student_id = a.student_id
            WHERE a.wpm IS NOT NULL AND {s_filter_s} GROUP BY 1, 2""", [wanted, include_unassigned])
        reviews = _rows(cur, """
            SELECT udise, MAX(reviewed_at) AS last_mentor_review, COUNT(*) AS mentor_reviews
            FROM mentor_reviews WHERE udise = ANY(%s::text[]) GROUP BY 1""", [wanted])
        surveys = _rows(cur, f"""
            SELECT c.laptop_id, c.student_id, jsonb_object_agg(c.wave, c.score) AS confidence
            FROM confidence_surveys c JOIN students s ON s.laptop_id = c.laptop_id AND s.student_id = c.student_id
            WHERE {s_filter_s} GROUP BY 1, 2""", [wanted, include_unassigned])
        unassigned = [] if (code and not only_unassigned) else _rows(cur, """
            SELECT laptop_id, serial_number, manufacturer, model, ram_gb, app_version, update_status, last_seen_at AS last_sync_at, own_key
            FROM laptop_directory WHERE udise IS NULL ORDER BY last_seen_at DESC""", [])
        cur.execute("SELECT COUNT(*) FROM rejected_events")
        not_saved = cur.fetchone()[0]

    extra: dict[tuple, dict[str, Any]] = {}
    for rows in (typing, acc, badges, helps, surveys, alone, capstones, typing_days, practice, lesson_wpm):
        for r in rows:
            extra.setdefault((r.pop("laptop_id"), r.pop("student_id")), {}).update(r)
    for st in students:
        x = extra.get((st["laptop_id"], st["student_id"]), {})
        def _pick(*keys):
            for k in keys:
                if x.get(k) is not None:
                    return x.get(k)
            return None
        st["typing"] = {
            "first_wpm": _pick("first_wpm", "ts_first_wpm", "la_first_wpm"),
            "latest_wpm": _pick("latest_wpm", "ts_latest_wpm", "la_latest_wpm"),
            "best_wpm": _pick("best_wpm", "ts_best_wpm", "la_best_wpm"),
            "latest_accuracy": _pick("latest_accuracy", "ts_latest_accuracy", "la_latest_accuracy"),
            "typing_runs": x.get("typing_runs") or x.get("typing_sessions") or x.get("la_runs") or 0,
        }
        st["badges"] = x.get("badges") or []
        st["hints"] = x.get("hints") or 0
        # "Needs help": told to call the teacher 2+ times in the last 7 days (one long pause is not a problem).
        st["needs_teacher"] = x.get("needs_teacher") or 0
        st["needs_help"] = st["needs_teacher"] >= NEEDS_HELP_MIN
        st["mentor_total"] = x.get("mentor_total") or 0
        st["stuck_on"] = x.get("stuck_on")
        st["confidence"] = x.get("confidence") or {}
        st["lessons_alone"] = x.get("lessons_alone") or 0
        st["lessons_alone_ids"] = x.pop("alone_ids", None) or []
        st["capstone"] = x.get("capstone") or []
        st["typing_days"] = x.get("typing_days") or 0
        st["typing_sessions"] = x.get("typing_sessions") or 0
        st["typing_minutes"] = float(x.get("typing_minutes") or 0)
        st["typing_minutes_week"] = float(x.get("typing_minutes_week") or 0)
    for st in students:
        done = st.get("done_lessons") or []
        s1 = [x for x in done if re.match(r"l[0-5]_", x or "")]
        alone = set(st.get("lessons_alone_ids") or [])
        # Stage 1 (laptop confidence) = levels 0-5. "Independently" = at least 80% of them with no hint.
        st["stage1_done"] = len(set(s1)) >= STAGE1_LESSONS
        st["stage1_alone"] = st["stage1_done"] and len(alone & set(s1)) >= 0.8 * STAGE1_LESSONS
        st.pop("lessons_alone_ids", None)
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
                "lessons_already_known", "stars", "attempts", "first_wpm", "latest_wpm", "best_wpm",
                "latest_accuracy", "badges", "hints", "needs_teacher", "confidence_start", "confidence_week4",
                "confidence_week8", "lessons_alone", "stage1_done", "stage1_alone", "typing_days", "typing_sessions", "typing_minutes", "typing_minutes_week", "capstone"]
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(cols)
        for st in students:
            flat = dict(st, **(st.get("typing") or {}), badges=" ".join(st.get("badges") or []),
                        capstone=" ".join(st.get("capstone") or []),
                        **{f"confidence_{k}": v for k, v in (st.get("confidence") or {}).items()})
            w.writerow([_cell(names.get(st["udise"], "") if c == "school" else flat.get(c)) for c in cols])
        return Response(buf.getvalue().encode("utf-8-sig"), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="pragati-report.csv"'})

    for s in schools:
        u = s["udise"]
        s["student_count"] = s.pop("students")
        s["last_sync_at"] = max((l["last_sync_at"] for l in laptops if l["udise"] == u and l["last_sync_at"]), default=None)
        s["laptops"] = [{k: v for k, v in l.items() if k != "udise"} for l in laptops if l["udise"] == u]
        rv = next((r for r in reviews if r["udise"] == u), {})
        s["last_mentor_review"], s["mentor_reviews"] = rv.get("last_mentor_review"), rv.get("mentor_reviews") or 0
        s["daily"] = [{k: v for k, v in d.items() if k != "udise"} for d in daily if d["udise"] == u]
        s["students"] = [{k: v for k, v in st.items() if k != "udise"} for st in students if st["udise"] == u]

    unassigned_students = [{k: v for k, v in st.items() if k != "udise"} for st in students if st["udise"] is None]
    unassigned_daily = [{k: v for k, v in d.items() if k != "udise"} for d in daily if d["udise"] is None]
    if include_unassigned and (unassigned or unassigned_students or unassigned_daily):
        last_u_sync = max(
            ([l["last_sync_at"] for l in unassigned if l.get("last_sync_at")]
             + [st["last_session_at"] for st in unassigned_students if st.get("last_session_at")]),
            default=None,
        )
        schools.append({
            "udise": "__unassigned__",
            "sama_school_id": None,
            "school": "Unassigned / Local Test Laptops",
            "district": "—",
            "state": "—",
            "partner_name": "Unassigned",
            "laptops_now": len(unassigned),
            "student_count": len(unassigned_students),
            "active_last_7_days": sum(1 for st in unassigned_students if st.get("last_session_at")),
            "sessions": sum(st.get("sessions") or 0 for st in unassigned_students),
            "minutes": round(sum(float(st.get("minutes") or 0) for st in unassigned_students), 1),
            "lessons_done": sum(st.get("lessons_done") or 0 for st in unassigned_students),
            "avg_lessons_per_student": round(sum(st.get("lessons_done") or 0 for st in unassigned_students) / len(unassigned_students), 1) if unassigned_students else 0,
            "last_activity_at": last_u_sync,
            "last_sync_at": last_u_sync,
            "laptops": unassigned,
            "last_mentor_review": None,
            "mentor_reviews": 0,
            "daily": unassigned_daily,
            "students": unassigned_students,
        })

    total_days: dict[str, dict[str, Any]] = {}
    for d in daily:
        t = total_days.setdefault(d["day"], {"day": d["day"], "schools_active": 0, "students_active": 0,
                                             "sessions": 0, "minutes": 0, "lessons_passed": 0,
                                             "new_students": 0, "laptops_setup": 0})
        t["schools_active"] += 1
        for k in ("students_active", "sessions", "minutes", "lessons_passed", "new_students", "laptops_setup"):
            t[k] = round(t[k] + (d[k] or 0), 1)
    summary = {
        "schools": len([s for s in schools if s["udise"] != "__unassigned__"]),
        "laptops": sum(len(s["laptops"]) for s in schools),
        "students": len(students),
        "active_last_7_days": sum(s["active_last_7_days"] or 0 for s in schools),
        "sessions": sum(s["sessions"] or 0 for s in schools),
        "minutes": round(sum(float(s["minutes"] or 0) for s in schools), 1),
        "lessons_done": sum(s["lessons_done"] or 0 for s in schools),
        "last_sync_at": max((s["last_sync_at"] for s in schools if s["last_sync_at"]), default=None),
    }
    summary["learning"] = _learning_measures(students)
    return {
        "generated_at": _out(datetime.now(timezone.utc)),
        "timezone": "Asia/Kolkata",
        "filters": {
            "udise": code or ("__unassigned__" if only_unassigned else None),
            "days": days,
            "from_date": d_from.isoformat() if d_from else None,
            "to_date": d_to.isoformat() if d_to else None,
            "since": _out(after) if after else None,
        },
        "summary": summary,
        "daily": sorted(total_days.values(), key=lambda x: x["day"], reverse=True),
        "schools": schools,
        "unassigned_laptops": unassigned,
        "records_not_saved": not_saved,
        "lesson_titles": _lesson_titles(),
    }
