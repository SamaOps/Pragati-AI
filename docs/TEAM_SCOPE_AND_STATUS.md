# Sama Didi (earlier: AI Didi, Computer Didi) — Current Scope, Usage Backend & Ops Guide

> **Prepared for:** Engineering, Product & Ops Team  
> **Repo:** `SamaOps/Pragati-AI` (`main`) · **Full Architecture:** [`TECHNICAL_ARCHITECTURE.md`](TECHNICAL_ARCHITECTURE.md)

---

## 1. Backend & Telemetry Pipeline — Status: Implemented & Live

The offline-first usage telemetry and Q&A curation pipeline is **implemented end-to-end**:

- **On each school laptop ([`pragya-app/pragya/store.py`](../pragya-app/pragya/store.py) & [`pragya/sync.py`](../pragya-app/pragya/sync.py)):**
  - All learning activity is saved locally in SQLite (`sync_queue`) so the app works 100% offline.
  - Whenever internet is available, `SyncManager` uploads batches of 50 every 5 minutes to `POST /sync` (Bearer-token authenticated), pulls team-approved answers (`GET /answers`) and syllabus updates (`GET /syllabus`), and wakes `AutoUpdater` immediately when online or when a newer `latest_version` is reported.
  - **Privacy-safe:** Raw audio never leaves the laptop; student names stay local unless `"sync_student_names": true` is explicitly configured.
- **Cloud Backend ([`sync-backend/main.py`](../sync-backend/main.py) on Render + [`sync-backend/schema.sql`](../sync-backend/schema.sql) on Supabase Postgres):**
  - `GET /health` — service health check (`"review": "ready"`).
  - `POST /sync` — idempotent ingestion into 17 PostgreSQL tables (`received_events` prevents duplicate counting on retries), returning `latest_version`.
  - `GET /analytics` & `GET /report` — interactive analytics dashboard ([`analytics.html`](../sync-backend/analytics.html)), school/student/laptop/session-log views, and CSV/JSON export.
  - `GET /review` — field question review UI ([`questions.html`](../sync-backend/questions.html)) for approving PII-scrubbed student questions into `didi_answers`.
  - **Key events collected:** `school_setup`, `student` profiles, `learning_sessions` (`duration_s`), `lesson_attempts` (`passed`, `stars`, `wpm`, `accuracy`, `helped`), `typing_sessions`, `skill_scores`, `help_events`, `student_badges`, `confidence_surveys`, `day_plans`, `mentor_reviews`, and PII-scrubbed `didi_questions`.

---

## 2. Current Scope of the Application

### A. Curriculum & Syllabus
- **Hands-On Digital Literacy ([`curriculum.json`](../pragya-app/ui/content/curriculum.json) — 10 Levels, 84 Lessons):**
  - **L0–L2:** Meet your laptop, mouse & touchpad games, keyboard & typing practice (`WPM` + accuracy).
  - **L3–L5:** Windows desktop & taskbar (simulations + real OS tasks), files & folders, everyday tools (Paint, Calculator, Notepad, Settings).
  - **L6–L8:** Internet, browser, safe app installs, cyber safety, daily work skills (letters, forms, emails, mock interview), and troubleshooting common laptop issues.
  - **L9:** English Speaking & Grammar (31 lessons across 5 stages, from everyday foundations to Class 8–12 speaking).
- **Class 5–12 Computer Syllabus ([`syllabus.json`](../pragya-app/ui/content/syllabus.json) — 8 Classes, 61 Units, 283 Cards):**
  - NCERT/CBSE-aligned lessons in Hindi and English with goals, examples, common mistakes, quizzes, and follow-up questions.
- **Additional Interactive Modes:**
  - **Daily Journey & Warm-up:** Spaced warm-up (sentence typing + games), AI Prompt Coach, Vocabulary Builder, and Tomorrow's Goal.
  - **Live Windows Tasks:** Guides students directly on the real Windows desktop and verifies completion.

### B. Desktop Experience
- **Floating Companion (`orb.html`):** Always-available Computer Didi helper for voice/text questions and desktop tasks.
- **Lessons & Syllabus Window (`index.html`):** Interactive bilingual curriculum, two-way comprehension checks (*"समझ आया?"*), simpler re-explanations, and quiz hints.
- **Offline-first & Auto-updating:** Runs without internet; downloads verified `ComputerDidiSetup.exe` / delta `ComputerDidiUpdate-*` releases (SHA-256 checked) and installs silently.

### C. Voice & AI Pipeline (100% Offline)
- **Listening (STT):** `Silero VAD` + `Whisper-small` (`faster-whisper` int8) + `Vosk` (wake word & live captions) + classroom noise/echo filter (`stt.py`).
- **Speaking (TTS):** Pre-recorded Didi lines → **SwaraVoice** offline Piper-WASM (`.onnx`) → Windows SAPI fallback.
- **7-Stage Answer Pipeline (≤ 15 s):** Safety filter → small talk/commands → **272 checked answers** (`faq.json` + `school.json`) → Class 5–12 syllabus → team-approved answers → local `llama.cpp` GGUF (`Gemma 4 E2B` on 8 GB RAM, `Qwen 2.5 1.5B` on 4 GB RAM) → output safety & PII-scrubbed question logging.

---

## 3. Teacher / Ops Controls & Pilot Verification

- **Teacher Dashboard:** Protected by backend-verified Teacher PIN (`teacher_pin_hash`), showing per-student progress, stars, typing speed, and CSV export.
- **Windows Ops Verification:** Run `Pragati.exe --pilot-check` (or `python -m pragya --pilot-check`) on a pilot laptop to verify mic/STT, SwaraVoice TTS, local LLM, and sync configuration end-to-end.
