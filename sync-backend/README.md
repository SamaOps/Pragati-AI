# Pragati AI — Lightweight Sync Backend (Render + Supabase Postgres)

Receives pseudonymous offline usage batches (`attempt`, `turn`, `rating`) from `pragya/sync.py` whenever a registered pilot laptop comes online. Payloads contain stable student IDs and learning-use details, but no student names, raw audio, or speech transcripts. No EC2 or SSH needed.

## Setup Steps (5 minutes)

### 1. Create the Database on Supabase (Free)
1. Go to [supabase.com](https://supabase.com) → **New Project**.
2. Go to **Project Settings → Database → Connection string (URI)** (use **Session pooler** URI for IPv4 compatibility on Render) and copy `DATABASE_URL`.
   - *(Optional)* You can also paste `schema.sql` into **Supabase SQL Editor** and click **Run** — or let `main.py` create the tables automatically on startup.

### 2. Deploy the API on Render
1. Push this repo (`sync-backend/` included) to GitHub.
2. Go to [render.com](https://render.com) → **New + → Web Service** → connect `Pragati-AI`.
3. Set:
   - **Root Directory:** `sync-backend`
   - **Runtime:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Under **Environment Variables**, add:
   - `DATABASE_URL` = your Supabase Postgres URI
   - `SYNC_TOKEN` = a secret random token the laptops use to upload (it is in every laptop's config)
   - `REPORT_TOKEN` = a different secret, only for the team, to read reports (`/report`, `/stats`, `/schools`,
     `/daily`) and to answer children's questions on `/review`. Never put it on a laptop. Make one with
     `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` and keep it in the team's password manager.
     Until it is set, `SYNC_TOKEN` also reads reports, but `/review` stays closed (it changes what every laptop
     says, so the laptops' token must never open it). Check after deploying: `GET /health` shows
     `"review": "ready"`.
5. Click **Deploy Web Service** and copy your Render URL (e.g. `https://pragati-sync.onrender.com`).

### 3. Connect Pilot Laptops (`pragya.config.json`)
Add your deployed URL and token to `pragya.config.json` on the laptops:
```json
{
  "sync_url": "https://pragati-sync.onrender.com/sync",
  "sync_token": "pragati-pilot-secret-2026"
}
```

### 4. View Usage Data
- **Supabase Dashboard:** Open **Table Editor** or run these in **SQL Editor**:
  - `SELECT * FROM pilot_summary;` totals: schools, laptops, children, active this week, sessions, minutes, lessons done
  - `SELECT * FROM school_summary;` per school: laptops, children, active this week, sessions, minutes, lessons done
  - `SELECT * FROM student_summary WHERE udise = '03170513903';` each child of one school: avatar, class,
    language, sessions, minutes, lessons done, stars, last time used
  - `SELECT * FROM student_progress WHERE student_id = '...';` one child, lesson by lesson
  - `SELECT * FROM daily_school_usage ORDER BY day DESC;` day by day (India time) per school: laptops used,
    children active, times used (sessions), minutes, lesson tries, lessons passed
  - `SELECT * FROM daily_student_usage WHERE udise = '03170513903' ORDER BY day DESC;` the same per child
  - `SELECT * FROM laptop_directory;` every laptop with its serial number, MAC, model and current school
- **One report API: `GET /report`** (header `Authorization: Bearer <REPORT_TOKEN>`). Everything up to the
  laptops' latest sync, in one JSON, times in India time (`2026-12-10T12:29:00+05:30`):

  ```
  summary            schools, laptops, students, active_last_7_days, sessions, minutes, lessons_done, last_sync_at
  daily[]            day, schools_active, students_active, sessions, minutes, lessons_passed
  schools[]          udise, school, district, state, partner_name, laptops_now, student_count, active_last_7_days,
                     sessions, minutes, lessons_done, avg_lessons_per_student, last_activity_at, last_sync_at
    laptops[]        laptop_id, serial_number, model, ram_gb, app_version, last_sync_at, assigned_at
    daily[]          day, laptops_used, students_active, sessions, minutes, attempts, lessons_passed
    students[]       student_id, name (only from laptops with "sync_student_names": true), avatar, cls, lang, experience, sessions,
                     minutes, last_session_at, stage (1-9), lessons_done, lessons_already_known, stars,
                     attempts, lessons_done_list
      daily[]        day, sessions, minutes, attempts, lessons_passed, stars
  unassigned_laptops[]  laptops that synced but have no school yet
  ```

  Options: `?udise=03170513903` one school, `?days=30` how many days of day-by-day rows (1-366),
  `?since=2026-12-10` only schools whose laptops synced at or after that time (what is new),
  `?format=csv` one row per child for Excel. Example:

  ```bash
  curl -H "Authorization: Bearer $REPORT_TOKEN" "https://pragati-ai-ke14.onrender.com/report?days=7"
  ```

  The smaller calls still work: `GET /stats`, `GET /schools`, `GET /schools/<udise>/students`,
  `GET /daily?udise=<udise>&days=30`.

### Database design (`schema.sql`)

Only what the pilot needs: which school, which laptop, which children, how often they learn, how far they got.

```
partners ─< schools ─< laptop_assignments >─ laptops
               └──────────< students >──────────┘
                              ├─< learning_sessions
                              └─< lesson_attempts
```

| Table | One row per | Key fields |
|---|---|---|
| `partners` | NGO partner | `ngo_id` (SAM-130), name |
| `schools` | school, as the laptops registered it from Sama's UDISE list | `udise` (11 digits), Sama school ID, type, state, district, city, pincode, `ngo_id` |
| `laptops` | laptop | random `laptop_id`, `serial_number`, `mac_address`, maker, model, RAM, app version, last seen |
| `laptop_assignments` | time a laptop belonged to a school | `laptop_id`, `udise`, `assigned_at`, `ended_at` (empty = now), `assigned_by` |
| `students` | child | `laptop_id` + random `student_id`, `udise`, `avatar`, class, language, laptop experience; `name` only if allowed (below) |
| `learning_sessions` | time a child used Pragati | `student_id`, `udise`, `started_at`, `ended_at`, `duration_s` |
| `lesson_attempts` | finished lesson try | `student_id`, `udise`, `lesson_id`, `passed`, `stars` (0-3), `mistakes`, `placed` (skipped as already known) |
| `received_events` | upload already applied | `laptop_id`, `local_event_id` (so a resent batch changes nothing) |

**Not collected:** what children said, voice recordings, typed text, voice-turn timings, smiley ratings
(the last two stay on the laptop for the teacher screen). Student names are sent only if the laptop's
`pragya.config.json` has `"sync_student_names": true`; use that only where the school and parents agreed.

**School of each row:** a child belongs to the school the laptop was in when the profile was made, and
their sessions and lessons count for that school even if the laptop is moved later. Rows that arrive
before the laptop's registration are linked to its first school as soon as it arrives.

A laptop has one open assignment at a time (a unique index enforces it).

**Full history:** the first time an updated laptop syncs, it sends everything it has ever recorded (every
child, every finished session, every lesson try), not only what happened after the update. A `history`
event comes first; the backend then removes the laptop's attempt copies from the old upload format, so
nothing is counted twice. Sessions and attempts keep their laptop ids, so a resend never doubles them.

**Upgrading an existing database:** run `schema.sql` again (safe to repeat). It creates the new tables and
copies the old JSON `sync_events` (profiles, finished sessions, lesson attempts) into them. After checking
the reports, the old table and column can be removed by hand:
`DROP TABLE sync_events CASCADE; ALTER TABLE laptops DROP COLUMN IF EXISTS school;`
