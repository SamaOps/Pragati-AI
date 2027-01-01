# Sama Didi (earlier: AI Didi, Computer Didi) — Sync, Analytics & Question Review Backend

FastAPI + PostgreSQL backend (Render + Supabase Postgres in pilot; AWS ECS Fargate + RDS in production) that receives pseudonymous offline usage batches from `pragya/sync.py`, serves the Analytics & Question Review dashboards, distributes team-approved Q&A and syllabus updates back to laptops, and broadcasts the latest release version.

**Privacy by design:** Payloads include pseudonymous laptop-generated `student_id`s, session durations, lesson attempts, typing metrics, help events, and PII-scrubbed field questions (`didi_questions`). Raw audio never leaves the laptop, and student names are synced only if `"sync_student_names": true` is explicitly enabled.

---

## 1. Quick Setup (Supabase + Render)

### 1. Create the Database on Supabase
1. Create a project on [supabase.com](https://supabase.com).
2. Copy the **Session pooler** URI (`DATABASE_URL`) from **Project Settings → Database → Connection string** (for IPv4 compatibility on Render).
   - `main.py` applies `schema.sql` automatically on startup (or you can run `schema.sql` manually in Supabase SQL Editor).

### 2. Deploy on Render
1. Connect `SamaOps/Pragati-AI` on [render.com](https://render.com) → **New Web Service**.
2. Set:
   - **Root Directory:** `sync-backend`
   - **Runtime:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
3. Add **Environment Variables**:
   - `DATABASE_URL` — Supabase Postgres URI
   - `SYNC_TOKEN` — token used by laptops for `POST /sync`, `GET /answers`, `GET /syllabus`, and `POST /ask`
   - `SYNC_TOKEN_OLD` *(only while changing the token)* — the token installed laptops already have; see "Changing the laptops' token"
   - `REPORT_TOKEN` — separate team-only secret (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`) for `/report`, `/stats`, `/schools`, `/daily`, `/questions`, and `/review`. Never put `REPORT_TOKEN` on a laptop. Verify `GET /health` shows `"review": "ready"`.
   - `GITHUB_RELEASE_REPO` *(optional, defaults to `SamaOps/Pragati-AI`)* — used to include `latest_version` in `POST /sync` responses
   - `GROQ_API_KEY` / `GEMINI_API_KEY` / `MISTRAL_API_KEY` *(optional)* — enables `POST /ask` online fallback

### 3. Run Locally
```bash
cd sync-backend
python3 -m uvicorn main:app --env-file .env --reload --host 127.0.0.1 --port 8000
```

### 4. Connect Pilot Laptops (`pragya.config.json`)
```json
{
  "sync_url": "https://pragati-ai-ke14.onrender.com/sync",
  "sync_token": "<SYNC_TOKEN>"
}
```

---

## 2. API Endpoints (`main.py`)

### Laptop Sync & Content Endpoints (`SYNC_TOKEN`)
| Endpoint | Purpose |
| :--- | :--- |
| `POST /sync` | Ingests batches of up to 50 queued events (`received_events` deduplicates retries), updates laptop `app_version` + `update_status`, and returns `{"ok", "received", "skipped", "latest_version"}`. |
| `GET /answers` | Returns team-approved bilingual Q&As (`didi_answers`) synced back to all laptops. |
| `GET /syllabus` | Serves updated Class 5–12 `syllabus.json` when changed. |
| `POST /ask` | Optional online AI fallback (Groq / Mistral / Gemini) when a laptop has internet and no local GGUF answer. |

### Team Dashboards & Reporting (`REPORT_TOKEN`)
| Endpoint | Purpose |
| :--- | :--- |
| `GET /analytics` · `GET /dashboard` | Serves [`analytics.html`](analytics.html) — School, Student, Session Logs, Typing WPM, Laptop Update Status, and CSV export. |
| `GET /review` | Serves [`questions.html`](questions.html) — Question Review tool for curating unanswered student questions (`didi_questions`). |
| `GET /questions` · `POST /answers` · `POST /answers/remove` · `POST /questions/ignore` | API endpoints powering the question review & approval workflow. |
| `GET /report` | Complete JSON report (IST timestamps) or Excel CSV (`?format=csv`). Supports `?udise=`, `?days=30`, and `?since=2026-12-15`. |
| `GET /stats` · `GET /schools` · `GET /schools/{udise}/students` · `GET /daily` | Lightweight JSON summary endpoints. |
| `GET /problems` | Records from laptops that could not be saved, kept as they came (`rejected_events`). |
| `POST /laptops/reset-key` | Forgets one laptop's own key (`{"laptop_id": "..."}`), after its Windows or its data was set up again. |
| `GET /health` | Health check showing DB connectivity and `"review": "ready"`. |

Example report export:
```bash
curl -H "Authorization: Bearer $REPORT_TOKEN" "https://pragati-ai-ke14.onrender.com/report?days=7"
```

### Changing the laptops' token without cutting any laptop off
Each laptop makes its own key and registers it at its first upload (app versions after 0.1.22; the server keeps only its SHA-256). A laptop with a key keeps working when the shared token changes. Older versions know only the shared token.
1. In Render set `SYNC_TOKEN_OLD` to the present token and `SYNC_TOKEN` to a new one. Both work. Put the new token in the setup folder for new laptops.
2. Wait until the dashboard (Laptops tab) shows that every laptop has its own key.
3. Remove `SYNC_TOKEN_OLD`. A laptop that was missed gets 401 and keeps its records until its `pragya.config.json` has the new token.

---

## 3. Database Schema (`schema.sql` — 18 Tables)

```
partners ─< schools ─< laptop_assignments >─ laptops
               └──────────< students >──────────┘
                              ├─< learning_sessions, lesson_attempts, typing_sessions
                              └─< skill_scores, help_events, student_badges, confidence_surveys, day_plans
```

| Table | One Row Per | Key Fields |
| :--- | :--- | :--- |
| `partners` | NGO partner | `ngo_id` (e.g. `SAM-130`), `name` |
| `schools` | School (by UDISE) | 11-digit `udise`, `sama_school_id`, `school_type`, `state`, `district`, `city`, `ngo_id` |
| `laptops` | Laptop | `laptop_id`, `serial_number`, `mac_address`, `manufacturer`, `model`, `ram_gb`, `app_version`, `update_status` (JSONB), `last_seen_at` |
| `laptop_assignments` | School assignment period | `laptop_id`, `udise`, `assigned_at`, `ended_at` (`NULL` = current), `assigned_by` |
| `students` | Student profile | `(laptop_id, student_id)`, `udise`, `avatar`, `cls`, `lang`, `experience`, `name` (only if `sync_student_names` is enabled) |
| `learning_sessions` | App sitting | `(laptop_id, session_id)`, `student_id`, `udise`, `started_at`, `ended_at`, `duration_s` |
| `lesson_attempts` | Finished lesson try | `(laptop_id, attempt_id)`, `student_id`, `lesson_id`, `passed`, `stars`, `mistakes`, `placed`, `wpm`, `accuracy`, `helped` |
| `typing_sessions` | Typing practice run | `(laptop_id, session_id)`, `source`, `active_seconds`, `wpm`, `accuracy`, `best_wpm`, `tricky_keys` |
| `skill_scores` | Measured skill metric | `(laptop_id, score_id)`, `skill`, `metric`, `value`, `lesson_id` |
| `help_events` | Stuck/hint escalation | `(laptop_id, help_id)`, `lesson_id`, `step`, `kind` (`hint` \| `together` \| `mentor`), `seconds` |
| `student_badges` | Earned milestone badge | `(laptop_id, student_id, badge_id)`, `earned_at` |
| `confidence_surveys` | Confidence / feedback check | `(laptop_id, student_id, wave)`, `answers` (JSONB), `score` |
| `day_plans` | Daily summary & goal | `(laptop_id, student_id, day)`, `lessons`, `warmup`, `goal_next`, `closed_at`, `target` (JSONB), `locked_at` |
| `mentor_reviews` | Weekly teacher check-in | `(laptop_id, review_id)`, `udise`, `students`, `note`, `reviewed_at` |
| `received_events` | Idempotency ledger | `(laptop_id, local_event_id)` — prevents duplicate counting on retries |
| `rejected_events` | Record that could not be saved | `(laptop_id, local_event_id)`, `kind`, `payload` (as it came), `reason` |
| `didi_questions` | Unanswered field question | `key`, `question`, `variants`, `asked`, `laptops`, `classes`, `ai_answer`, `status` (`new` \| `answered` \| `ignored`) |
| `didi_answers` | Team-approved answer | `key`, `questions`, `answer_hi`, `answer_en`, `status` (`approved` \| `removed`) |

All tables have PostgreSQL Row-Level Security (RLS) enabled, and the report views are closed to Supabase's public API keys.
