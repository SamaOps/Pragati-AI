# Pragati AI: Architecture and System Design

Offline-first voice learning companion for Windows laptops (8 GB RAM target, zero internet required for student learning).

---

## 1. System Overview & Implemented Stack

| Layer | Technology / Component | Role |
|---|---|---|
| **Desktop Shell** | Python 3.11 + `pywebview` (Edge WebView2 on Windows) + `127.0.0.1` HTTP bridge ([`pragya/main.py`](pragya-app/pragya/main.py)) | Native desktop window with token-protected (`X-Pragati-Token`) local API and `Host` validation |
| **Process Supervisor** | [`pragya/guard.py`](pragya-app/pragya/guard.py) | Single-instance lock, rotating logs (`pragya.log`), automatic crash recovery (up to 3 restarts in 10 min) |
| **Student UI** | Floating Desktop Companion ([`ui/orb.html`](pragya-app/ui/orb.html)) + Lessons & Games Window ([`ui/index.html`](pragya-app/ui/index.html)) | Two-way interactive lessons (31 lessons across L0–L7), Tech Words, Keyboard Trainer, Live Windows Tasks, Teacher Dashboard |
| **Speech-to-Text (STT)** | `whisper-small` (`faster-whisper` int8) + `silero_vad.onnx` + `vosk-model-small-hi-0.22` / `en-in-0.4` ([`pragya/stt.py`](pragya-app/pragya/stt.py)) | Whisper handles accurate Hindi/English/Hinglish transcription; Silero VAD filters classroom noise; Vosk powers live partial captions, wake word, and fast command fallback |
| **Text-to-Speech (TTS)** | **SwaraVoice** (`ui/swara-voice/`, Piper-WASM offline) + `speechSynthesis` fallback ([`ui/js/voice.js`](pragya-app/ui/js/voice.js)) | Offline Indian Hindi (`hi_IN-priyamvada-medium.onnx`) and Indian-accented English (`Indian_accent_1.onnx`) bundled inside the app |
| **AI Tutor & Routing** | **Gemma 4 E2B-it (`Q4_0`, 2.7 GB)** via `llama-cpp-python` / `llama-server` + FAQ Matcher ([`pragya/llm.py`](pragya-app/pragya/llm.py)) | Command routing → curated bilingual FAQ (`faq.json`) → grounded offline LLM with per-student/per-screen isolated conversation memory |
| **Safety & OS Guardrails** | [`pragya/safety.py`](pragya-app/pragya/safety.py) + [`pragya/actions.py`](pragya-app/pragya/actions.py) | Input/output content filtering, whitelisted apps/actions only, file checks restricted to student's folder |
| **Local Storage** | SQLite WAL (`synchronous=FULL`) ([`pragya/store.py`](pragya-app/pragya/store.py)) | Stores student profiles, progress, stars, sessions, turn telemetry, and offline `sync_queue` |
| **Cloud Usage Sync** | [`pragya/sync.py`](pragya-app/pragya/sync.py) → [`sync-backend/main.py`](sync-backend/main.py) (Render FastAPI) → Supabase Postgres | Periodically uploads anonymized usage batches (`student_profile`, `session`, `attempt`, `turn`, `rating`) when online |
| **Auto-Update & CI** | [`pragya/updater.py`](pragya-app/pragya/updater.py) + [`.github/workflows/release.yml`](.github/workflows/release.yml) + Inno Setup ([`pragati.iss`](pragya-app/tools/installer/pragati.iss)) | GitHub Actions builds `ComputerDidiSetup.exe`; app checks GitHub Releases, verifies SHA-256, stages `.exe` atomically, and installs silently on exit |

---

## 2. High-Level Architecture

```mermaid
flowchart TB
  subgraph Laptop["School Laptop (100% Offline Runtime)"]
    subgraph UI["pywebview Windows (X-Pragati-Token protected)"]
      COMP["Desktop Companion (orb.html)"]
      LESSONS["Lessons, Games & Teacher UI (index.html)"]
      TTS["SwaraVoice TTS (Piper-WASM + .onnx)"]
    end

    subgraph Core["Python App Core (pragya/)"]
      API["Api & OrbApi (api.py, agent/service.py)"]
      STT["STT Engine (Whisper-small + Silero VAD + Vosk)"]
      LLM["Helper (Commands -> FAQ -> Gemma 4 E2B)"]
      SAFE["Safety & OS Actions (safety.py, actions.py)"]
      STORE["SQLite Store (WAL + sync_queue)"]
      SYNC["SyncManager (sync.py)"]
      UPD["AutoUpdater (updater.py)"]
    end

    DB[("Local SQLite (pragya.db)")]
    MOD[["External Models (models/ · 3.2 GB)"]]
  end

  subgraph Cloud["Cloud Services (Online Only)"]
    RENDER["Render FastAPI (sync-backend/main.py)"]
    SUPA[("Supabase Postgres (laptops, sync_events)")]
    GH["GitHub Releases (ComputerDidiSetup.exe + SHA-256)"]
  end

  COMP & LESSONS <-->|127.0.0.1 + Token| API
  COMP & LESSONS --> TTS
  API --> STT & LLM & SAFE & STORE
  STT & LLM --> MOD
  STORE <--> DB
  SYNC <--> STORE
  SYNC -->|POST /sync when online| RENDER --> SUPA
  UPD -->|Check & verify SHA-256| GH
```

---

## 3. Core Design Principles

1. **Offline-first, zero-blocking network calls:** Every student feature (lessons, games, voice input, voice output, AI tutor, and local progress) runs 100% locally. `SyncManager` and `AutoUpdater` run on background daemon threads and silently skip when offline.
2. **Local API & Teacher security:** The embedded `127.0.0.1` HTTP server rejects non-localhost `Host` headers and requires a per-launch random `X-Pragati-Token` injected into HTML. Teacher endpoints require a backend-verified PIN session (`_teacher_authed`).
3. **Isolated student memory:** `Helper._histories` is keyed by `{student_id}:{screen}` and cleared on logout/session end so one student's chat never leaks into another's.
4. **Safe AI & OS boundaries:** The LLM never invents facts outside curated material when facts are available, all inputs/outputs pass `Safety` filters, and desktop automation is strictly limited to whitelisted apps (`Notepad`, `Paint`, `Calculator`, `Explorer`, `Browser`) and the student's practice folder.
5. **Small updates, external models:** `ui/` (including SwaraVoice `.onnx` voices) is bundled inside `ComputerDidiSetup.exe`, while `models/` (`3.2 GB`: Gemma 4 E2B + Whisper-small + Vosk + Silero VAD) and `pragya.config.json` sit beside `Pragati.exe` so OTA updates remain lightweight and never overwrite local models or config.

---

## 4. Voice & AI Turn Pipeline

1. **Capture & Noise Filtering:** Microphone audio (`16 kHz` mono) passes through `Silero VAD` (`silero_vad.onnx`) to detect speech start/end.
2. **Transcription:** `Whisper-small` (`faster-whisper` int8 on CPU) transcribes Hindi, English, and Hinglish; `Vosk` provides live partial words during speech and a fast constrained-grammar fallback for short commands.
3. **Intent & Answer Resolution:**
   - Check deterministic command/navigation intents (`next`, `back`, `explain_simpler`, `example`, `open_app`, etc.).
   - Check curated bilingual FAQ (`ui/content/faq.json`) and glossary (`tech_terms.json`).
   - If unanswered and permitted, query `Gemma 4 E2B-it` with grounded facts, scoped history, and `Safety` output checks.
   - Log structured turn telemetry (`turns` table + `sync_queue`).
4. **Speech Output:** `SwaraVoice` (`ui/js/voice.js` → `swaraVoice.js`) synthesizes Hindi (`hi_IN-priyamvada-medium.onnx`) or Indian English (`Indian_accent_1.onnx`) locally in WebView2.

---

## 5. Offline-to-Online Sync & Auto-Update

### Usage Sync (`sync-backend/`)
- Local events (`student_profile`, `session` with `duration_s`, `attempt`, `turn`, `rating`) are queued in SQLite without PII (no student names or raw audio).
- Every 5 minutes when online, `SyncManager` posts batches (`laptop_id`, `school`, `app_version`, `events[]`) with `Authorization: Bearer <sync_token>` to Render (`POST /sync`), which writes idempotently (`UNIQUE (laptop_id, local_event_id)`) into Supabase Postgres (`laptops`, `sync_events`, `pilot_summary`).

### Auto-Update (`pragya/updater.py`)
- Pushing a version tag (`vX.Y.Z`) triggers `.github/workflows/release.yml` on Windows to build `ComputerDidiSetup.exe` + SHA-256 and publish a GitHub Release.
- On startup (after 15 s), `AutoUpdater` checks GitHub Releases (using `update_github_repo` + read-only `update_token` for private repos), verifies `sha256`, atomically stages `updates/Pragati-Setup-<version>.exe`, and launches the silent Inno Setup installer (`/VERYSILENT`) cleanly on app exit.
