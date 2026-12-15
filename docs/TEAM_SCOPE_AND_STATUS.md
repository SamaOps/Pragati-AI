# Pragati AI — Current Scope, Usage Backend & Ops Testing Guide

> **Prepared for:** Engineering, Product & Ops Team  
> **Repo:** `SamaOps/Pragati-AI` (`main`)

---

## 1. Backend Code for Usage Data — Status: Implemented & Live

The offline-first usage telemetry pipeline is **implemented end-to-end**:

- **On each school laptop ([`pragya-app/pragya/store.py`](../pragya-app/pragya/store.py) & [`pragya/sync.py`](../pragya-app/pragya/sync.py)):**
  - All learning activity is saved locally in SQLite (`sync_queue`) so the app works 100% offline.
  - Whenever internet is available, `SyncManager` uploads batches every 5 minutes to `POST /sync` (Bearer-token authenticated).
  - **Privacy-safe:** Never sends student names or raw audio.
- **Cloud Backend ([`sync-backend/main.py`](../sync-backend/main.py) on Render + [`sync-backend/schema.sql`](../sync-backend/schema.sql) on Supabase Postgres):**
  - `GET /health` — service health check.
  - `POST /sync` — receives batches and stores them in `laptops` and `sync_events` (duplicate-safe via `UNIQUE (laptop_id, local_event_id)`).
  - `GET /stats` — returns `pilot_summary` (`active_laptops`, `active_students`, `hindi_students`, `english_students`, `total_minutes`, `total_attempts`, `passed_attempts`, `total_voice_turns`, `confused_turns`, `total_ratings`).
  - **Events collected:**
    1. `student_profile`: anonymous `student_id`, class (`cls`), language (`hi`/`en`), prior experience.
    2. `session`: `start` / `end` with `duration_s` (time spent).
    3. `attempt`: `lesson_id`, `passed`, `stars` (0–3).
    4. `turn`: `screen` (`lessons`/`desktop`), STT confidence (`conf`), `command`, `source` (`faq`/`ai`/`none`), `latency_ms`, `confused` (whether the child said *"समझ नहीं आया"*).
    5. `rating`: student smiley feedback per lesson.

---

## 2. Current Scope of the Application

### A. What Learning Is Included (31 Lessons across 8 Levels + Live Practice)
- **L0 — Meet your laptop (2):** Parts of a laptop; Switch on, switch off, take care.
- **L1 — Mouse and touchpad (5):** Click (pop balloons), Double-click (open gifts), Drag (fill basket), Right-click (magic menu), Scroll (find the star).
- **L2 — Keyboard (4):** Find the letter; Space/Enter/Backspace/Shift; Type your name; Typing practice.
- **L3 — The Windows screen (3):** Desktop, taskbar & Start; Open/minimize/maximize/close; Real-laptop practice.
- **L4 — Files and folders (3):** What are files & folders; Make a real folder; Write & save a file.
- **L5 — Everyday tools (3):** Draw in Paint; Calculator; Sound and brightness.
- **L6 — Internet, browser and apps (5):** What is the internet; Use a browser; Download a file; Install an app safely; Stay safe online.
- **L7 — Daily work skills (6):** Write a leave letter; Fill a job application form; Reply to an employer's email; Read aloud in English; Introduce yourself; Mock job interview.
- **Additional Interactive Modes:**
  - **Tech Words Glossary:** Simple Hindi/English explanations + everyday examples.
  - **Live Windows Tasks (Missions):** Guides students directly on the real Windows desktop (checks if they actually opened Paint/Notepad or created a folder).
  - **Keyboard Trainer:** Interactive key-by-key practice.

### B. Student Mode
- **Two-part Desktop Experience:**
  1. **Floating Desktop Companion (Jarvis-style):** Small always-available assistant that introduces itself, answers questions, and guides students through real Windows tasks.
  2. **Lessons & Games Window:** Full interactive curriculum with two-way checks (*"समझ आया?"*), simpler re-explanations, everyday examples, and quiz hints.
- **Offline-first & Auto-updating:** Runs without internet; stages and applies updates on exit when connected (`GitHub Releases`).

### C. Voice Chat (Offline STT + TTS)
- **Listening (STT):** **Whisper-small** (primary Hindi & English recognition) + **Silero VAD** (filters classroom background noise) + **Vosk** (wake-word & live caption/command backup).
- **Speaking (TTS):** **SwaraVoice** (offline Hindi + Indian-English voice, bundled inside the app).
- **Interaction:** Tap mic orb or press `Ctrl+Space` (push-to-talk default for noisy classrooms; optional wake word).

### D. Normal Chat (Text + Curated FAQ + Offline AI Tutor)
- Text input box + quick-action chips for students or teachers.
- **Answer pipeline:** Command matcher → Curated bilingual FAQ (`faq.json`) → Offline AI Tutor (**Gemma 4 E2B** on 8 GB RAM laptops, **Qwen 2.5 1.5B** fallback on 4 GB RAM) with strict child-safety filtering (`safety.py`).
- Per-student & per-screen isolated AI conversation memory.

### E. Teacher Mode (Current Pilot Features — Basic, Not Extensive Yet)
- **Included today:**
  - Backend-enforced PIN login (`123456` default, prompt to change) & logout.
  - Class overview: list of students, stars/progress, and automatic **`stuck:<lesson_id>`** flags.
  - Per-student attempt history & **CSV export** to `Documents/Pragati/`.
  - **AI Answer Review:** Approve (`✓`) or reject (`✗`) new answers generated by the offline AI.
  - Manual **Sync Now** and **Check for Updates** controls.
- **Not yet built (future scope):** Multi-school cloud web portal, role-based teacher accounts, bulk student CSV import, or rich cloud analytics charts (currently viewed via Supabase SQL/Table Editor or `GET /stats`).

### F. Multiple Profiles
- Multiple students can share one school laptop.
- Each profile stores `name` (kept local-only), `cls` (grade), `lang` (`hi` / `en`), `avatar`, and prior laptop `experience`.
- Progress, stars, session history, and AI chat memory are isolated per student profile.

---

## 3. Ops Team Real-Device Testing Checklist
1. **Build / Download `.exe`:** Download `ComputerDidiSetup.exe` from GitHub Releases (`v0.1.0+`).
2. **Prepare USB folder:** Place `ComputerDidiSetup.exe` + `models\` folder + `pragya.config.json` (with `sync_url`, `sync_token`, `update_github_repo`, `update_token`) together on a USB drive.
3. **Install on Windows 10/11 (8 GB RAM recommended):** Run `ComputerDidiSetup.exe` (no admin password required).
4. **Verify:**
   - Run `Pragati.exe --pilot-check` (or check mic, SwaraVoice TTS, Gemma LLM, and lesson flow).
   - Test offline mode, then connect Wi-Fi and verify rows appear in Supabase `laptops` and `sync_events`.
