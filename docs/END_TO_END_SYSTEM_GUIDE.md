# Pragya AI — End-to-End Engineering & System Guide

**Audience:** Engineering, AI, and Product team  
**Scope:** Complete offline architecture, AI/voice stack, what is AI vs. rule-based, end-to-end runtime flows, and developer/pilot runbooks for **Pragya AI** (`pragya-app/`).

---

## 1. System Overview & Hard Constraints

Pragya AI is a **100% offline** desktop voice companion and computer-skills tutor built for refurbished school laptops (4–8 GB RAM, CPU-only, no internet).

| Constraint | Target | How We Satisfy It |
|---|---|---|
| **Offline-first** | 0 external network calls | All UI assets, SQLite DB, STT, TTS, and LLM run locally via loopback `127.0.0.1` |
| **Low RAM / CPU** | `< 4 GB` RAM, `< 6 GB` disk | Quantized 4-bit LLM (`Q4_K_M`), lightweight `int8` Kokoro TTS, small Vosk / CTranslate2 `int8` Whisper |
| **Latency** | `< 3 s` STT, `< 10 s` spoken reply | Warm in-process/sidecar LLM, `/no_think` prompts, capped token budgets, adaptive RMS VAD |
| **Minor Safety** | No open chat, no data leaves device | Input/output `Safety` blocklists, whitelisted `ALLOWED_ACTIONS` / `ALLOWED_APPS`, zero audio stored |

---

## 2. High-Level Architecture

```mermaid
flowchart TB
  subgraph UI["Desktop UI (pywebview + local 127.0.0.1 HTTP bridge)"]
    ORB["Jarvis Floating HUD (ui/orb.html + ui/js/orb.js)<br/>Welcome Intro · Tech Terms · Keyboard Lab · Live Tasks · Voice/Text"]
    APP["Lessons & Games Window (ui/index.html)<br/>Profiles · Curriculum · Typing/Mouse/Browser Sims · Teacher Mode"]
  end

  subgraph Core["Pragya App Core (pragya/)"]
    MAIN["main.py — Local HTTP Server (/orb-api/*, /api/*) + Window Lifecycle"]
    SVC["agent/service.py — OrbApi + Event Outbox (/orb-api/poll)"]
    BRAIN["agent/brain.py — Agent + Guide Runner + Live Tasks + Tech Terms"]
    API["api.py — Lessons Bridge + Speech Eval + Store"]
    LLM["llm.py — Helper (Hardware Tiering, RAG Q&A, AI Router, B2/B3 Eval)"]
    SAFETY["safety.py — Input/Output Blocklists & URL/Phone/Sentence Guards"]
    ACT["actions.py — Whitelisted App Launch & Real Folder/File Checks"]
    STORE["store.py — SQLite (WAL mode) + CSV Export"]
  end

  subgraph Engines["Local AI Engines (100% Offline)"]
    STT["stt.py — Dual-Engine STT (Whisper int8 + Vosk) + Adaptive RMS VAD"]
    TTS["tts.py — Script-Aware Hinglish TTS (Kokoro-82M / Piper / OS SAPI)"]
    GGUF["Qwen2.5-1.5B-Instruct Q4_K_M (llama-cpp-python or llama-server)"]
  end

  ORB <--> MAIN
  APP <--> MAIN
  MAIN <--> SVC
  MAIN <--> API
  SVC <--> BRAIN
  BRAIN --> LLM
  BRAIN --> ACT
  API --> LLM
  API --> STT
  API --> TTS
  API --> STORE
  LLM --> SAFETY
  LLM <--> GGUF
```

---

## 3. Models & Libraries Used

| Layer | Active Model / Engine | Location / Package | Purpose |
|---|---|---|---|
| **LLM (Brain — 8 GB+)** | **Gemma 4 E2B-it (`Q4_0`, 2.6 GB)** | `models/llm/gemma-4-E2B-it-Q4_0.gguf` via `llama-cpp-python` / `llama-server` | Primary tutor model on 8 GB+ RAM laptops (`choose_model()`) |
| **LLM (Brain — 4 GB)** | **Qwen2.5-1.5B-Instruct (`Q4_K_M`, 1.0 GB)** | `models/llm/qwen2.5-1.5b-instruct-q4_k_m.gguf` | Automatic low-RAM fallback on 4 GB laptops |
| **STT (Primary Free Speech)** | **Whisper-small** (`faster-whisper` `int8` CPU) | `models/stt/whisper-small/` | Primary STT for voice commands, Hinglish, and B2/B3 |
| **STT (VAD)** | **Silero VAD** (`silero_vad.onnx`, 2.1 MB) | `models/stt/silero_vad.onnx` (`pragya/vad.py`) | Speech onset & end-of-speech detection |
| **STT (Literal / Wake)** | **Vosk** (`en-in` 0.4 + `hi` 0.22) | `models/stt/vosk-model-small-en-in-0.4`, `vosk-model-small-hi-0.22` | B1 read-aloud word confidence, wake word, and fallback |
| **TTS (Indian Voice)** | **Kokoro-82M** (`int8` ONNX, `hf_alpha`) + `.ogg` clips | `models/tts/kokoro/kokoro-v1.0.int8.onnx` + `voices-v1.0.bin`, `ui/audio/` | Warm Hindi + English (`hi` + `en-gb` at `0.88x`), Devanagari respelling |
| **Sync & Auto-Update** | **`SyncManager` & `AutoUpdater`** | `pragya/sync.py`, `pragya/updater.py`, SQLite `sync_queue` | Offline-queued anonymized progress sync & SHA-256 verified updates |

---

## 4. What Is AI vs. Rule-Based / Curated

| Component | Mode | How It Works |
|---|---|---|
| **Voice Command Intent Routing** (`Helper.route_command`) | **AI (Qwen 2.5 1.5B)** | Understands natural Hindi, English, and Hinglish utterances and outputs structured JSON `{"action", "target", "reply"}`. Constrained strictly to `ALLOWED_ACTIONS` and `ALLOWED_APPS`. |
| **Student Q&A** (`Helper.ask`) | **AI (RAG-grounded)** | Matches relevant facts from `ui/content/faq.json` and lets Qwen 2.5 generate a tailored 2-sentence answer (falls back to static FAQ if LLM is not yet ready). |
| **Tech Term Explainer** (`Helper.explain_term`) | **AI + Curated Glossary** | Grounds Qwen 2.5 with `ui/content/tech_terms.json` to explain terms (*Desktop, Icon, Cursor, Folder, Shortcut, Browser, AI*) with real-laptop examples. |
| **Spoken English Evaluation** (`Helper.evaluate_speech`) | **AI + Deterministic Fallback** | Scores `grammar_stars` (1–5), `fluency_stars` (1–5), `grammar_fixes`, `better_phrase`, and `feedback_text` in JSON; uses WPM/word-count rules in Tier C fallback. |
| **Interactive Keyboard Lab** (`KBD_LESSONS` in `ui/js/orb.js`) | **Deterministic** | Listens to real `keydown` events (`Enter`, `Space`, `Backspace`, `Shift+A`, `Ctrl/Cmd+S/C/V`) with live 3D keycap feedback. |
| **Live Screen Tasks & Safety** (`actions.py`, `safety.py`) | **Deterministic** | File/folder verification inside `Documents/Pragya/` and child-safety input/output filters are 100% rule-based so the LLM can never execute arbitrary OS actions. |

---

## 5. End-to-End Runtime Flows

### 5.1 Startup & Interactive Student Intro
1. `python -m pragya` (`pragya/main.py`) starts a local `127.0.0.1:<free_port>` HTTP server (`_start_local_server`) serving `ui/`, `/orb-api/*`, and `/api/*`.
2. Launches the floating Jarvis HUD (`orb.html`, `440×540`, `on_top=True`, `private_mode=True`) in the bottom-right corner.
3. `orb.js` connects via `window.pywebview.api` or falls back automatically to `orbHttpApi()` (`/orb-api/*`).
4. `OrbApi.boot()` returns hardware/STT/TTS capabilities + Pragya's Hindi/English intro (`Agent.intro_message()`).
5. `orb.js` displays the **Interactive Welcome Card (`#intro`)** with 4 quick-start tiles (**Computer Words**, **Keyboard Practice**, **Live Screen Task**, **Games & Lessons**) and speaks the greeting via Kokoro TTS.

### 5.2 Voice Command Loop (STT → AI → Action/Reply → TTS)
1. Student taps the orb face, `🎙️`, or presses `Ctrl+Space` → `OrbApi.listen()` calls `STT.listen(..., mode="agent")`.
2. `stt.py` records 16 kHz mono PCM, detects end-of-speech via **Adaptive RMS VAD** (850 ms silence hangover), and transcribes via Whisper (if present) or Vosk.
3. `Agent.handle()` checks `Safety.check_input()`, active guide controls, and then calls `Helper.route_command()` (Qwen 2.5 1.5B with 3-turn memory).
4. `Agent._execute_ai_action()` runs the whitelisted action (open app, adjust volume, start live task, explain tech term, answer question) and queues `say` / `ui` events.
5. `orb.js` drains `/orb-api/poll`, updates the chat feed/card, and synthesizes **script-segmented Indian Hinglish speech** via `TTS.synth()` (`hi` + `en-gb` with `_normalize_for_indian_tts()`).

### 5.3 Interactive Learning Modules in the Jarvis HUD
- **💡 Computer Words (`#terms`)**: Steps through 9 core tech terms from `ui/content/tech_terms.json`, rendering custom inline SVG illustrations (`TERM_SVGS`) + AI/glossary explanations + **🔊 Replay**.
- **⌨️ Keyboard Practice (`#keys`)**: 7-step live keyboard & shortcut trainer (`Enter`, `Space`, `Backspace`, `Shift+A`, `Ctrl/Cmd+S`, `Ctrl/Cmd+C`, `Ctrl/Cmd+V`) with real-time `keydown` verification.
- **🎯 Live Screen Task (`#task`)**: Opens the student's real practice folder (`Documents/Pragya/...`) and/or Notepad/TextEdit, then verifies completion in real time using `actions.check()` when the student taps **Check my work**.
- **📚 Games & Lessons (`open_lessons()`)**: Opens the full `index.html` curriculum window (typing tutor, mouse games, simulated browser/inbox, B1–B3 speaking exercises, and Teacher PIN dashboard with CSV export).

---

## 6. Key Files Map

| File | Responsibility |
|---|---|
| `pragya-app/pragya/main.py` | App entrypoint, local HTTP API bridge, Jarvis & Lessons window lifecycle |
| `pragya-app/pragya/api.py` | Public API for Lessons UI (`listen`, `speak`, `ask`, `evaluate_speech`, `agent_command`, `check`, `export_csv`) |
| `pragya-app/pragya/llm.py` | Hardware tier detection, `llama-cpp-python` / `llama-server` runner, AI router, RAG Q&A, B2/B3 evaluator, term explainer |
| `pragya-app/pragya/stt.py` | Dual-engine STT (`faster-whisper` / `whisper.cpp` + Vosk), adaptive RMS VAD, wake word |
| `pragya-app/pragya/tts.py` | Script-aware Hinglish TTS (`Kokoro-82M`, `Piper`, custom `tts_command`), Indian acronym normalization |
| `pragya-app/pragya/agent/brain.py` | Desktop agent brain, AI action executor, guide runner, live tasks, tech terms |
| `pragya-app/pragya/agent/service.py` | `OrbApi` bridge, background thread execution, `/orb-api/poll` event outbox |
| `pragya-app/ui/orb.html`, `ui/css/orb.css`, `ui/js/orb.js` | Jarvis floating HUD (Welcome card, Tech Terms SVGs, Keyboard Lab, Live Tasks, Chat feed) |
| `pragya-app/ui/content/tech_terms.json`, `faq.json`, `agent.json`, `voice.json` | Curriculum data, FAQ knowledge base, desktop guides, and voice persona settings |

---

## 7. Developer & Pilot Commands

### Run Desktop App (Jarvis HUD + On-Demand Lessons)
```bash
cd "/Users/sama/Desktop/Pragati AI/pragya-app"
.venv/bin/python -m pragya
```
*(Optional flags: `--with-lessons` opens both windows on start; `--lessons-only` opens only the curriculum window; `--debug` enables DevTools.)*

### Run Browser Preview (without `pywebview`)
```bash
cd "/Users/sama/Desktop/Pragati AI/pragya-app"
.venv/bin/python tools/dev_server.py
```
Open `http://127.0.0.1:8766/` (Lessons) or `http://127.0.0.1:8766/orb.html` (Jarvis HUD).

### Optional: Download Whisper Small Model for Production Hinglish STT
```bash
cd "/Users/sama/Desktop/Pragati AI/pragya-app"
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', local_dir='models/stt/whisper-small')"
```

### Run Unit Tests
```bash
cd "/Users/sama/Desktop/Pragati AI/pragya-app"
.venv/bin/python -m unittest discover -s tests -v
```
*(Current status: **64 tests** passing across `test_agent.py`, `test_conversation.py`, `test_core.py`, `test_pilot.py`, and `test_qa.py`.)*

### Build Windows Pilot Installer (on Windows 10/11)
```powershell
cd pragya-app
powershell -ExecutionPolicy Bypass -File tools\build_windows.ps1
```
Produces `dist\Pragya\Pragya.exe` with bundled `models\` and `bin\`.
