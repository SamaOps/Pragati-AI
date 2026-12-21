# Computer Didi (Pragati AI): Technical Architecture & System Design

**Offline-first bilingual (Hindi & English) AI voice tutor for Class 5–12 computer skills on donated Windows laptops (4–8 GB RAM).**  
*No internet required for lessons, voice recognition, AI answers, or speech output; the cloud is used only for batched telemetry sync, human-reviewed answer updates, and OTA app releases.*

---

## 1. Key System Metrics (Verified from Codebase)

| Metric | Value | Source |
| :--- | :--- | :--- |
| **AI cost per answer** | ₹0 (100% on-device open models) | [`pragya/llm.py`](../pragya-app/pragya/llm.py) |
| **Internet required to learn** | 0 (lessons, STT, LLM, TTS, storage all local) | [`pragya/main.py`](../pragya-app/pragya/main.py) |
| **Hands-on Digital Literacy** | 10 levels, 84 interactive lessons | [`ui/content/curriculum.json`](../pragya-app/ui/content/curriculum.json) |
| **Class 5–12 Computer Syllabus** | 8 classes, 61 units, 283 lesson cards (HI + EN) | [`ui/content/syllabus.json`](../pragya-app/ui/content/syllabus.json) |
| **Curated Checked Answer Bank** | 272 items (114 laptop FAQ + 158 school/NCERT) | [`ui/content/faq.json`](../pragya-app/ui/content/faq.json), [`school.json`](../pragya-app/ui/content/school.json) |
| **Cloud Cost (AWS Mumbai prod)** | ~₹7 / laptop / month at 10,000 laptops | Production sizing (ap-south-1) |

---

## 2. High-Level System Architecture (Three Layers, One Boundary)

Everything a student interacts with lives **on the school laptop** and runs **100% offline**. The cloud sits behind an optional internet boundary for batched telemetry, team-approved answers, and signed/checksummed app updates. If the cloud is unreachable for weeks, students continue learning uninterrupted.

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
    MOD[["Models Folder (~3.5 GB, installed via USB, never overwritten by OTA)"]]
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
  API_GW <-->|GET /answers (approved Q&A sync)| SYNC
  TOOLS <--> PG
  UPD -->|Check + SHA-256 verify| GH
```

---

## 3. Repository & Component Breakdown

### 3.1 Desktop Application (`pragya-app/`)
| Module / File | Responsibility |
| :--- | :--- |
| [`pragya/main.py`](../pragya-app/pragya/main.py) | Launches `127.0.0.1` HTTP server (with `Host` check & per-launch `X-Pragati-Token`), creates `pywebview` windows, handles CLI flags (`--with-lessons`, `--lessons-only`, `--update-now`, `--pilot-check`). |
| [`pragya/guard.py`](../pragya-app/pragya/guard.py) | Single-instance file lock, rotating `pragya.log`, automatic restart on crash (up to 3 restarts in 10 minutes). |
| [`pragya/api.py`](../pragya-app/pragya/api.py) & [`agent/service.py`](../pragya-app/pragya/agent/service.py) | Exposes local endpoints for lessons, student profiles, progress, speech, Q&A, teacher PIN auth, and desktop companion control. |
| [`pragya/stt.py`](../pragya-app/pragya/stt.py) & [`pragya/vad.py`](../pragya-app/pragya/vad.py) | `16 kHz` mic capture → `Silero VAD` (`silero_vad.onnx`) → `Whisper-small` (`faster-whisper` int8) for Hindi/English/Hinglish → `Vosk` (`vosk-model-small-hi-0.22`, `en-in-0.4`) for wake word & live partials → classroom noise/echo filter. |
| [`pragya/tts.py`](../pragya-app/pragya/tts.py) & [`ui/js/voice.js`](../pragya-app/ui/js/voice.js) | Three-tier voice fallback: pre-recorded Didi lines → **SwaraVoice** offline Piper-WASM (`hi_IN-priyamvada-medium.onnx`, `Indian_accent_1.onnx`) → Windows SAPI fallback. |
| [`pragya/llm.py`](../pragya-app/pragya/llm.py), [`qa.py`](../pragya-app/pragya/qa.py), [`syllabus.py`](../pragya-app/pragya/syllabus.py), [`answers.py`](../pragya-app/pragya/answers.py) | 7-stage answer pipeline capped at ≤ 15 seconds, RAM-aware GGUF selection (`Gemma 4 E2B` / `Qwen 2.5 1.5B` via `llama-server.exe` or `llama-cpp-python`), plus isolated per-student/per-screen memory (`ai_memory.py`). |
| [`pragya/safety.py`](../pragya-app/pragya/safety.py) | Input/output safety filters blocking harmful content and routing self-harm/distress queries to caring teacher/trusted-adult guidance. |
| [`pragya/actions.py`](../pragya-app/pragya/actions.py), [`agent/winos.py`](../pragya-app/pragya/agent/winos.py), [`winfix.py`](../pragya-app/pragya/winfix.py) | Whitelisted OS helper (`Notepad`, `Paint`, `Calculator`, `Explorer`, `Browser`, volume/brightness, screenshot, folder creation), DPI-aware window placement, and Windows UI automation checks. |
| [`pragya/store.py`](../pragya-app/pragya/store.py) | Local SQLite (`WAL` mode, `synchronous=FULL`) storing profiles, sessions, lesson attempts, typing WPM, skill scores, help events, badges, confidence surveys, and `sync_queue`. |
| [`pragya/sync.py`](../pragya-app/pragya/sync.py) & [`schools.py`](../pragya-app/pragya/schools.py) | Background `SyncManager` uploading queued events in batches of 50 every 5 min, fetching team-approved answers, resolving UDISE school codes, and waking `AutoUpdater` on successful online sync. |
| [`pragya/updater.py`](../pragya-app/pragya/updater.py) | Checks GitHub Releases (`ComputerDidiSetup.exe` / `ComputerDidiUpdate-*` and legacy `Pragati*` fallback), verifies SHA-256, wakes immediately when `/sync` reports online or a newer `latest_version`, stages atomically, and runs silent Inno Setup on exit/start. |
| [`ui/`](../pragya-app/ui) | Interactive frontend: `index.html`, `orb.html`, `mascot.js` (Computer Didi portrait & animations), `lessons.js`, `games.js`, `sims.js`, `stages.js` (AI Coach), `syllabus.js`, `vocab.js`, `didi.js` (daily journey & warm-up), `screens.js`. |

### 3.2 Cloud Sync & Analytics Backend (`sync-backend/`)
| File | Responsibility |
| :--- | :--- |
| [`sync-backend/main.py`](../sync-backend/main.py) | FastAPI service: `POST /sync` (device-token auth, idempotent event ingestion), `GET /answers` (approved Q&A distribution), `GET /analytics`, `GET /report` (CSV/JSON), `GET /questions` (field question review). |
| [`sync-backend/schema.sql`](../sync-backend/schema.sql) | 17-table PostgreSQL schema with RLS enabled, keyed by UDISE school codes and `(laptop_id, local_event_id)` idempotency. |
| [`sync-backend/analytics.html`](../sync-backend/analytics.html) & [`questions.html`](../sync-backend/questions.html) | Team dashboards for school/student progress, typing WPM, session durations, laptop update status, CSV export, and reviewing unanswered student questions. |

### 3.3 Build, Release & Offline Evaluation (`tools/`, `.github/workflows/`, `question-review/`)
| Component | Responsibility |
| :--- | :--- |
| [`.github/workflows/release.yml`](../.github/workflows/release.yml) | Tag-triggered (`vX.Y.Z`) Windows build (`PyInstaller` + `Inno Setup 6`), SHA-256 generation, GitHub Release publishing, and automated end-to-end `update-test` (installs previous release, runs `--update-now`, verifies upgrade). |
| [`pragya-app/tools/build_windows.ps1`](../pragya-app/tools/build_windows.ps1) & [`pragati.iss`](../pragya-app/tools/installer/pragati.iss) | Packages `ComputerDidiSetup.exe`, delta `ComputerDidiUpdate-<old>-to-<new>.exe`, and ready-to-copy `dist\usb\` pendrive bundle (with external `models/` and `computer_didi.ico`). |
| [`question-review/`](../question-review) | Field-question evaluation and curation scripts (`apply.py`, `reject.py`, `approvals.json`, `eval-2026-12-18.csv`) feeding verified answers into `didi_answers`. |

---

## 4. Answer Pipeline (Cheapest, Fastest & Safest First)

Didi treats the local LLM as a **last resort**, resolving common questions deterministically from checked content before generating anything (every path is capped at **≤ 15 seconds**):

```mermaid
flowchart LR
  Q["Spoken / Typed Question"] --> S1["1. Safety Filter (input)"]
  S1 -->|Blocked / Self-harm| CARE["Safe / Teacher-care Reply"]
  S1 -->|OK| S2["2. Small Talk & Intents"]
  S2 -->|Match| OUT["Speak Reply"]
  S2 -->|No match| S3["3. Checked Answer Bank (272 items, phonetic match)"]
  S3 -->|Match| OUT
  S3 -->|No match| S4["4. Class 5–12 Syllabus (283 cards, scoped to student's class)"]
  S4 -->|Match| OUT
  S4 -->|No match| S5["5. Team-Approved Field Answers (synced from cloud)"]
  S5 -->|Match| OUT
  S5 -->|No match| S6["6. Local GGUF Model (llama.cpp, grounded in matched facts)"]
  S6 --> S7["7. Output Safety Filter + Log Question (PII-scrubbed) for Review"] --> OUT
```

1. **Input Safety Check**: Blocks harmful queries; self-harm phrases trigger a caring reply pointing to a teacher or trusted adult.
2. **Small Talk & Commands**: Greetings, feelings, and desktop navigation/app commands.
3. **Checked Answer Bank (272 items)**: `faq.json` (114 laptop items) + `school.json` (158 school items), matched with phonetic/sound-alike folding (`fold`, `fold_kb`) so misheard Hindi ASR still resolves accurately.
4. **Class-Scoped Syllabus (283 cards)**: `syllabus.py` matches against the student's own class level (Classes 5–12) so a Class 6 student receives a Class 6 explanation.
5. **Team-Approved Answers**: Staff-written answers from field question reviews, synced down to every laptop.
6. **Local Open LLM (`llama.cpp`)**: Runs in-process/local server with thinking disabled (for speed within the 15 s budget), grounded in matched facts, in the student's selected language.
7. **Output Safety & Review Queue**: Output passes `Safety` checks; unanswered/novel questions are PII-scrubbed (student name, phone numbers, and emails stripped) and queued for `didi_questions` review.

---

## 5. Curriculum & Learning Architecture

### 5.1 Hands-On Digital Literacy (`curriculum.json`: 10 Levels, 84 Lessons)
- **L0–L2**: Meet your laptop, mouse/touchpad games, keyboard & typing speed (`WPM` + accuracy).
- **L3–L5**: Windows desktop & taskbar (simulations + real OS tasks), files & folders, everyday apps (Paint, Calculator, Notepad, Settings).
- **L6–L8**: Internet, browser, safe app installs, cyber safety, daily work skills (letters, forms, emails, mock interview), troubleshooting common laptop issues.
- **L9**: **English Speaking & Grammar** (31 lessons across 5 stages: everyday foundations, grammar basics, sentence building, everyday conversation, advanced Class 8–12 speaking).
- **Daily Journey (`didi.js`)**: Greeting → 2-min spaced Warm-up → New lesson → Typing gym → AI Prompt Coach → Tomorrow's goal & confidence check.

### 5.2 Class 5–12 Computer Syllabus (`syllabus.json`: 61 Units, 283 Cards)
| Classes | Standard / Alignment | Units | Cards |
| :--- | :--- | :---: | :---: |
| **5–7** | Grade-appropriate computer basics & computational thinking | 14 | 67 |
| **8** | CBSE Computational Thinking and AI | 6 | 24 |
| **9–10** | NCERT/CBSE Computer Applications (165) | 17 | 72 |
| **11–12** | NCERT/CBSE Computer Science (083) + Informatics Practices (065) | 24 | 120 |

Each card contains a learning goal, simple explanation, example, common mistake, practice task, quiz, and suggested follow-up questions in both Hindi and English.

---

## 6. Classroom Resilience & Hardware Adaptation

| Classroom Challenge | System Behavior |
| :--- | :--- |
| **No internet for weeks** | 100% of learning runs offline; events wait in SQLite `sync_queue` and upload idempotently (`(laptop_id, local_event_id)`) when Wi-Fi returns. |
| **4 GB vs 8 GB RAM laptops** | **8 GB**: runs `Gemma 4 E2B` (1,024-token context, Hindi + English). **4 GB**: selects `Qwen 2.5 1.5B` (768-token context), falling back to checked Hindi answers if the smaller model's Hindi quality is insufficient. |
| **Noisy classrooms** | `Silero VAD` + echo/noise filter drops classroom chatter; after 2 recognition misses, Didi offers on-screen typing; mute button silences TTS anytime. |
| **Crashes or power cuts** | `guard.py` watchdog restarts the app; SQLite `WAL` (`synchronous=FULL`) preserves progress; daily local backups are kept. |
| **Slow LLM responses** | Hard 15-second cap per answer; any late model answer is cached for instant replay next time. |
| **Bad OTA updates** | SHA-256 verified before staging; CI `update-test` installs every new release over the previous release on a real Windows runner before publishing. |

---

## 7. Data Flow, Privacy & Database Design

### 7.1 Local-Only vs Cloud-Synced Data
- **Never leaves the laptop**: Raw microphone audio (processed in memory and discarded), student names (off by default unless `sync_student_names` is explicitly enabled), teacher PIN (stored hashed).
- **Synced in batches of 50 (when online)**: Random laptop-generated `student_id`, class, language, `learning_sessions` (`duration_s`), `lesson_attempts` (`stars`, `mistakes`, `wpm`, `accuracy`, `helped`), `typing_sessions`, `skill_scores`, `help_events`, `student_badges`, `confidence_surveys`, `day_plans`, laptop hardware/version metadata, UDISE school code, and PII-scrubbed `didi_questions`.

### 7.2 PostgreSQL Schema (`sync-backend/schema.sql` — 17 Tables)
- **Registry & Fleet**: `partners`, `schools` (keyed by 11-digit UDISE), `laptops`, `laptop_assignments`, `students`.
- **Learning Telemetry**: `learning_sessions`, `lesson_attempts`, `typing_sessions`, `skill_scores`, `help_events`, `student_badges`, `confidence_surveys`, `day_plans`, `mentor_reviews`.
- **Idempotency & Q&A Loop**: `received_events`, `didi_questions`, `didi_answers`.
- **Security**: Separate `sync_token` (laptops can only `POST /sync` and `GET /answers`) vs `report_token` (team analytics/exports). All tables have PostgreSQL Row-Level Security (RLS) enabled.

---

## 8. Vendor Independence & Cloud Production Design

### 8.1 Zero Vendor Lock-In (Open Models & Open Standards)
- **LLM**: `Gemma 4 E2B` / `Qwen 2.5 1.5B` (Apache-2.0) via `llama.cpp` (MIT, OpenAI-compatible local API — any GGUF model can be swapped in).
- **STT**: `Whisper-small` (MIT), `Vosk` (Apache-2.0), `Silero VAD` (MIT); `AI4Bharat IndicWhisper` (MIT) under evaluation.
- **TTS**: `Piper` / `SwaraVoice` (MIT) + recorded lines + Windows SAPI.
- **Cloud**: Standard Python (`FastAPI`) + `PostgreSQL` — portable across Render/Supabase (pilot) and AWS Mumbai (production) with zero laptop code changes (only the sync URL changes).

### 8.2 Production Cloud (AWS Mumbai `ap-south-1` — Data Residency in India)
- **Compute**: Sync API on **ECS Fargate (ARM/Graviton)** behind an Application Load Balancer.
- **Database**: **Amazon RDS PostgreSQL** (Multi-AZ, encrypted at rest, automated backups + PITR).
- **Storage & Delivery**: **S3 + CloudFront** for installers, delta patches, and backups; **Secrets Manager**, **IAM**, and **CloudWatch** for security and monitoring.
- **Estimated Monthly Cost**: ~₹4,500/mo at 100 laptops (~₹45/laptop), ~₹22,700/mo at 2,000 laptops (~₹11/laptop), ~₹66,000/mo at 10,000 laptops (~₹7/laptop).

---

## 9. Safety & Four-Level Evaluation Framework

1. **Model Level**: Offline evaluation suite (45-question baseline: 15/16 syllabus, 11/19 real pilot questions, 6/10 red-team prompts — scaling to 500 double-labelled items and 100 red-team prompts with 100% red-team pass gate before release).
2. **Product Level**: Every lesson, question, answer source, and latency is logged and synced for weekly field review.
3. **User Level**: Typing WPM, accuracy, and unassisted lesson completion tracked per student, paired with pre/post practical skills checks.
4. **Impact Level**: ₹0 marginal AI cost per answer; cost per student reaching target digital-literacy proficiency.
