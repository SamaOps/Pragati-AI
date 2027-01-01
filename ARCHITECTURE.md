# Sama Didi (earlier: AI Didi, Computer Didi): Architecture & System Design

**Offline-first bilingual (Hindi & English) AI voice tutor for Class 5–12 computer skills on donated Windows laptops (4–8 GB RAM).**  
*Zero internet is required for lessons, voice recognition, AI answers, or speech output; the cloud is used only for batched telemetry sync, team-approved Q&A updates, and checksum-verified OTA releases.*

> See also [`docs/TECHNICAL_ARCHITECTURE.md`](docs/TECHNICAL_ARCHITECTURE.md) for the grant-aligned technical brief.

---

## 1. Verified System Metrics

| Metric | Value | Source |
| :--- | :--- | :--- |
| **AI cost per answer** | ₹0 (100% on-device open models) | [`pragya/llm.py`](pragya-app/pragya/llm.py) |
| **Internet required to learn** | 0 (lessons, STT, LLM, TTS, SQLite all local) | [`pragya/main.py`](pragya-app/pragya/main.py) |
| **Hands-on Digital Literacy** | 10 levels, 84 interactive lessons | [`curriculum.json`](pragya-app/ui/content/curriculum.json) |
| **Class 5–12 Computer Syllabus** | 8 classes, 61 units, 283 lesson cards (HI + EN) | [`syllabus.json`](pragya-app/ui/content/syllabus.json) |
| **Checked Answer Bank** | 272 items (114 laptop FAQ + 158 school/NCERT) | [`faq.json`](pragya-app/ui/content/faq.json), [`school.json`](pragya-app/ui/content/school.json) |
| **Cloud Database** | 17 PostgreSQL tables, idempotent per-event sync | [`schema.sql`](sync-backend/schema.sql) |
| **Production Cloud Cost** | ~₹7 / laptop / month at 10,000 laptops (AWS Mumbai) | Production sizing (`ap-south-1`) |

---

## 2. High-Level System Architecture (Three Layers, One Boundary)

Everything a student touches runs **100% offline** on the school laptop. The dashed internet boundary separates local learning from cloud telemetry sync, approved Q&A updates, and OTA releases. If the cloud is unreachable for weeks, students continue learning uninterrupted.

```mermaid
flowchart TB
  subgraph Laptop["School Laptop (Windows 10/11 · 4–8 GB RAM · 100% Offline)"]
    subgraph UI["Desktop UI — pywebview + Edge WebView2 (127.0.0.1 + X-Pragati-Token)"]
      ORB["Floating Companion (orb.html, orb.js)"]
      APP["Lessons, Games, Syllabus & Teacher UI (index.html, screens.js, syllabus.js)"]
      TTS["Speech Output: Recorded Lines → SwaraVoice Piper-WASM (.onnx) → Windows SAPI"]
    end

    subgraph Core["Python 3.11 Core (pragya/)"]
      GUARD["Supervisor & Crash Recovery (guard.py)"]
      API["Local HTTP Bridge & API (main.py, api.py, agent/service.py)"]
      STT["Listening Pipeline (stt.py, vad.py): Silero VAD + Whisper-small + Vosk + Noise Filter"]
      LLM["Answer Pipeline (llm.py, syllabus.py, answers.py, qa.py, prompting.py, safety.py)"]
      WIN["OS Screen Helper & Guardrails (actions.py, agent/winos.py, winfix.py)"]
      STORE["SQLite WAL Store + Sync Queue (store.py)"]
      SYNC["Background Sync Manager (sync.py)"]
      UPD["Background Auto-Updater (updater.py)"]
    end

    DB[("Local SQLite (pragya.db)")]
    MOD[["External Models (~3.5 GB, installed via USB, never overwritten by OTA)"]]
  end

  subgraph Cloud["Cloud Backend & Ops (Online Only)"]
    API_GW["Sync API — FastAPI (sync-backend/main.py) · Pilot: Render / Prod: AWS ECS Fargate"]
    PG[("PostgreSQL (17 tables) · Pilot: Supabase / Prod: Amazon RDS Mumbai")]
    TOOLS["Team Tools: Analytics Dashboard, Question Review, CSV Export"]
    GH["GitHub Actions → Releases (ComputerDidiSetup.exe + ComputerDidiUpdate + SHA-256)"]
  end

  ORB & APP <-->|Token-protected local HTTP| API
  API --> TTS
  API --> STT & LLM & WIN & STORE
  STT & LLM --> MOD
  STORE <--> DB
  SYNC <--> STORE
  SYNC -->|POST /sync (batches of 50, every 5 min)| API_GW --> PG
  API_GW <-->|GET /answers + latest_version hint| SYNC
  SYNC -->|Wake on online / newer version| UPD
  TOOLS <--> PG
  UPD -->|Check + SHA-256 verify| GH
```

---

## 3. Component & Module Design

### 3.1 Desktop Application (`pragya-app/`)
| Layer / Module | Responsibility |
| :--- | :--- |
| **Shell & Bridge** ([`main.py`](pragya-app/pragya/main.py)) | Embedded `127.0.0.1` HTTP server (`Host` validation + per-launch `X-Pragati-Token`), `pywebview` Edge WebView2 windows, CLI flags (`--with-lessons`, `--lessons-only`, `--update-now`, `--pilot-check`). |
| **Watchdog** ([`guard.py`](pragya-app/pragya/guard.py)) | Single-instance lock, rotating `pragya.log`, automatic crash recovery (up to 3 restarts in 10 min). |
| **API & Companion** ([`api.py`](pragya-app/pragya/api.py), [`agent/service.py`](pragya-app/pragya/agent/service.py)) | Local RPC/HTTP endpoints for profiles, lessons, voice, Q&A, teacher PIN auth, and floating companion state. |
| **Listening (STT)** ([`stt.py`](pragya-app/pragya/stt.py), [`vad.py`](pragya-app/pragya/vad.py)) | `16 kHz` mic capture → `Silero VAD` (`silero_vad.onnx`) → `Whisper-small` (`faster-whisper` int8, Hindi/English/Hinglish) → `Vosk` (wake word & live partial captions) → classroom noise/echo filter. |
| **Voice (TTS)** ([`tts.py`](pragya-app/pragya/tts.py), [`voice.js`](pragya-app/ui/js/voice.js)) | Three-tier fallback: pre-recorded Didi lines → **SwaraVoice** offline Piper-WASM (`hi_IN-priyamvada-medium.onnx`, `Indian_accent_1.onnx`) → Windows SAPI. |
| **AI & Answers** ([`llm.py`](pragya-app/pragya/llm.py), [`qa.py`](pragya-app/pragya/qa.py), [`syllabus.py`](pragya-app/pragya/syllabus.py), [`answers.py`](pragya-app/pragya/answers.py), [`ai_memory.py`](pragya-app/pragya/ai_memory.py), [`prompting.py`](pragya-app/pragya/prompting.py)) | 7-stage answer pipeline capped at ≤ 15 s, RAM-aware GGUF model selection (`Gemma 4 E2B` / `Qwen 2.5 1.5B` via `llama.cpp`), and isolated `{student_id}:{screen}` memory. |
| **Safety & OS Actions** ([`safety.py`](pragya-app/pragya/safety.py), [`actions.py`](pragya-app/pragya/actions.py), [`agent/winos.py`](pragya-app/pragya/agent/winos.py), [`winfix.py`](pragya-app/pragya/winfix.py)) | Input/output child-safety filtering, DPI-aware window placement, and whitelisted desktop tasks (`Notepad`, `Paint`, `Calculator`, `Explorer`, `Browser`, volume/brightness, screenshots). |
| **Local Storage** ([`store.py`](pragya-app/pragya/store.py)) | SQLite (`WAL` mode, `synchronous=FULL`) for profiles, sessions, lesson attempts, typing WPM, skill scores, help events, badges, confidence surveys, and `sync_queue`. |
| **Sync & Directory** ([`sync.py`](pragya-app/pragya/sync.py), [`schools.py`](pragya-app/pragya/schools.py)) | Uploads queued batches of 50 every 5 min, pulls approved Q&A + syllabus updates, resolves UDISE school codes, and wakes `AutoUpdater` on successful online sync. |
| **Auto-Updater** ([`updater.py`](pragya-app/pragya/updater.py)) | Checks GitHub Releases (`ComputerDidiSetup.exe` / `ComputerDidiUpdate-*` + legacy `Pragati*` fallback), verifies SHA-256, resumes partial downloads, stages atomically, and installs silently on exit/start. |
| **Frontend UI** ([`ui/`](pragya-app/ui)) | `index.html`, `orb.html`, `mascot.js` (Computer Didi portrait & clap/mood animations), `lessons.js`, `games.js`, `sims.js`, `stages.js` (AI Coach), `syllabus.js`, `vocab.js`, `didi.js`, `screens.js`. |

### 3.2 Cloud Sync & Analytics Backend (`sync-backend/`)
| File | Responsibility |
| :--- | :--- |
| [`sync-backend/main.py`](sync-backend/main.py) | FastAPI service: `POST /sync` (device-token auth, idempotent ingestion, returns cached `latest_version`), `GET /answers`, `GET /analytics`, `GET /report` (CSV/JSON), `GET /questions` (field Q&A review). |
| [`sync-backend/schema.sql`](sync-backend/schema.sql) | 17-table PostgreSQL schema with Row-Level Security (RLS), UDISE school registry, and `(laptop_id, local_event_id)` deduplication. |
| [`analytics.html`](sync-backend/analytics.html) & [`questions.html`](sync-backend/questions.html) | Team dashboards for school/student progress, session logs, typing WPM, laptop update status, CSV export, and question curation. |

---

## 4. Seven-Stage Answer Pipeline (≤ 15 s)

Didi tries deterministic, checked content before generating anything — keeping answers accurate, instant, and ₹0:

```mermaid
flowchart LR
  Q["Spoken / Typed Question"] --> S1["1. Input Safety Filter"]
  S1 -->|Blocked / Self-harm| CARE["Safe / Teacher-care Reply"]
  S1 -->|OK| S2["2. Small Talk & OS Commands"]
  S2 -->|Match| OUT["Speak Reply"]
  S2 -->|No match| S3["3. Checked Answer Bank (272 items, phonetic match)"]
  S3 -->|Match| OUT
  S3 -->|No match| S4["4. Class 5–12 Syllabus (283 cards, scoped to student's class)"]
  S4 -->|Match| OUT
  S4 -->|No match| S5["5. Team-Approved Field Answers (synced from cloud)"]
  S5 -->|Match| OUT
  S5 -->|No match| S6["6. Local GGUF Model (llama.cpp, grounded in matched facts)"]
  S6 --> S7["7. Output Safety Filter + Log PII-scrubbed Question"] --> OUT
```

---

## 5. Classroom Resilience & Hardware Adaptation

| Challenge | System Behavior |
| :--- | :--- |
| **No internet for weeks** | 100% of learning runs offline; events queue in SQLite `sync_queue` and upload idempotently when Wi-Fi returns. |
| **4 GB vs 8 GB RAM laptops** | **8 GB:** runs `Gemma 4 E2B` (1,024-token context, Hindi + English). **4 GB:** selects `Qwen 2.5 1.5B` (768-token context), falling back to checked Hindi answers when needed. |
| **Noisy classrooms** | `Silero VAD` + echo/noise filter drops classroom chatter; after 2 recognition misses, Didi offers typing; mute button silences TTS anytime. |
| **Short Wi-Fi / hotspot windows** | `SyncManager` immediately wakes `AutoUpdater` (`wake(force=...)`) upon any successful `/sync` if the updater was `idle`/`offline_or_error` or if `/sync` reports a newer `latest_version`. |
| **Crashes or power cuts** | `guard.py` restarts the app; SQLite `WAL` (`synchronous=FULL`) preserves progress; daily local backups are kept. |
| **Bad OTA releases** | SHA-256 verified before staging; GitHub Actions `update-test` installs every release over the previous release on Windows before publishing. |

---

## 6. Data Flow, Privacy & Scaling

- **Never leaves the laptop:** Raw microphone audio (processed in memory and discarded), student names (off by default unless `sync_student_names` is enabled), and hashed teacher PIN.
- **Synced in batches of 50:** Random laptop `student_id`, class, language, `learning_sessions` (`duration_s`), `lesson_attempts` (`stars`, `wpm`, `accuracy`, `helped`), `typing_sessions`, `skill_scores`, `help_events`, `student_badges`, `confidence_surveys`, `day_plans`, UDISE school code, laptop version/update status, and PII-scrubbed `didi_questions`.
- **Database & Backend Scaling:** Pilot runs on Render + Supabase (~21 MB used for ~22k rows; 500 MB free tier holds ~1.5–2M rows). Production target is **AWS Mumbai (`ap-south-1`)** with ECS Fargate (ARM/Graviton), Multi-AZ Amazon RDS PostgreSQL, and S3 + CloudFront (~₹45/laptop/mo at 100 laptops, ~₹11 at 2,000, ~₹7 at 10,000), keeping all data in India.
