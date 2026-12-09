"""Lightweight offline-sync receiver for Pragati AI laptops.

Deployable on Render (connected to Supabase Postgres or Render Postgres) with zero EC2 setup.
"""
from __future__ import annotations

import hmac
import json
import os
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
SYNC_TOKEN = os.environ.get("SYNC_TOKEN", "").strip()
ALLOWED_KINDS = {"attempt", "turn", "rating", "student_profile", "session"}


class SyncEventIn(BaseModel):
    id: int
    kind: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str | None = None


class SyncBatchIn(BaseModel):
    laptop_id: str = Field(min_length=1, max_length=120)
    school: str = Field(default="", max_length=200)
    app_version: str = Field(default="", max_length=40)
    events: list[SyncEventIn] = Field(default_factory=list, max_length=200)


def _check_auth(authorization: str | None) -> None:
    if not SYNC_TOKEN:
        return
    expected = f"Bearer {SYNC_TOKEN}"
    if not authorization or not hmac.compare_digest(authorization, expected):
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
    return {"service": "Pragati Sync Backend", "status": "ok", "health": "/health", "sync": "POST /sync"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/sync")
def ingest_sync(
    batch: SyncBatchIn,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _check_auth(authorization)

    accepted = 0
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO laptops (laptop_id, school, app_version, last_seen_at)
                VALUES (%s, %s, %s, now())
                ON CONFLICT (laptop_id) DO UPDATE SET
                  school = CASE WHEN EXCLUDED.school <> '' THEN EXCLUDED.school ELSE laptops.school END,
                  app_version = CASE WHEN EXCLUDED.app_version <> '' THEN EXCLUDED.app_version ELSE laptops.app_version END,
                  last_seen_at = now()
                """,
                (batch.laptop_id, batch.school, batch.app_version),
            )
            for ev in batch.events:
                if ev.kind not in ALLOWED_KINDS:
                    continue
                student_id = str(ev.payload.get("student_id") or "")
                cur.execute(
                    """
                    INSERT INTO sync_events (laptop_id, local_event_id, kind, student_id, payload, event_at)
                    VALUES (%s, %s, %s, %s, %s::jsonb, COALESCE(NULLIF(%s, '')::timestamptz, now()))
                    ON CONFLICT (laptop_id, local_event_id) DO NOTHING
                    """,
                    (
                        batch.laptop_id,
                        int(ev.id),
                        ev.kind,
                        student_id,
                        json.dumps(ev.payload, ensure_ascii=False),
                        ev.created_at or "",
                    ),
                )
                accepted += 1
        conn.commit()
    return {"ok": True, "received": accepted}


@app.get("/stats")
def stats(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _check_auth(authorization)
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM pilot_summary")
            row = cur.fetchone()
            cols = [d.name for d in cur.description]
    return dict(zip(cols, row)) if row else {}
