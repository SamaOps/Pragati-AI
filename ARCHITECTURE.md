# Pragati AI: Architecture and System Design

Offline voice learning companion for Sama's donated laptops.
Companion to *Pragati AI Prototype: BRD and FSD* · Updated to match the implemented system (`pragya-app/`).

> **Implemented Production Stack:** Python 3.11 + `pywebview` (Edge WebView2 on Windows / WebKit on macOS) + `127.0.0.1` HTTP bridge (`pragya/main.py`). Runs **Gemma 4 E2B-it Q4_0** (`>= 7.5 GB` RAM) or **Qwen2.5-1.5B-Instruct Q4_K_M** (4 GB fallback) via `llama-cpp-python` / `llama-server`, **Whisper-small (`faster-whisper` int8) + Silero VAD + Vosk** for STT, **Kokoro-82M (`int8`) + pre-rendered `.ogg`** for TTS, **SQLite WAL + offline-to-online `SyncManager`**, and **SHA-256 `AutoUpdater`**.

---

## 0. TL;DR (Implemented Decisions)

| Decision | Choice | Why |
|---|---|---|
| App shell | **Python + `pywebview`** + local `127.0.0.1` HTTP bridge | Lightweight native window (`Edge WebView2` on Windows), zero Node/Rust toolchain, rapid iteration |
| Desktop UX | **Jarvis Floating HUD (`ui/orb.html`)** + **Lessons Window (`ui/index.html`)** | Starts as a friendly floating assistant; hides orb automatically when full Lessons/Games window opens |
| Speech-to-text | **Whisper-small (`faster-whisper` int8)** primary + **Vosk (`en-in`, `hi`)** for B1 read-aloud, wake word & fallback | Whisper handles Indian-accented free speech & Hinglish; Vosk gives literal word confidence for B1 |
| End-of-speech | **Silero VAD (`silero_vad.onnx`)** + adaptive RMS fallback (`pragya/vad.py`) | Accurate speech onset/end-of-speech detection on noisy classroom laptops |
| Language model | **Gemma 4 E2B-it (`Q4_0`, 2.6 GB)** on 8 GB+ laptops; **Qwen2.5-1.5B-Instruct (`Q4_K_M`, 1.0 GB)** on 4 GB laptops | Apache-2.0, hardware-tiered via `choose_model()` in `pragya/llm.py` |
| Text-to-speech | **Kokoro-82M (`kokoro-v1.0.int8.onnx`, `hf_alpha`)** + pre-rendered `.ogg` clips (`ui/audio/`) | 0 ms for fixed lesson lines; live Indian-accented Hindi/English with Devanagari respelling |
| Database & Sync | **SQLite** (WAL mode, `synchronous=FULL`) + **`SyncManager` (`pragya/sync.py`)** | Survives forced shutdown; queues anonymized events locally and syncs when online |
| Auto-Update | **`AutoUpdater` (`pragya/updater.py`)** | Checks `update_manifest_url` when online, verifies SHA-256, atomically swaps `ui/content/` |
| Safety | Input/output `Safety` filters + whitelisted `ALLOWED_ACTIONS` / `ALLOWED_APPS` + `guard.py` watchdog | Minors safety; LLM can never run arbitrary OS commands |

---

## 1. Context and constraints that drive the design

From the BRD/FSD, the hard constraints are:

1. **Zero network, ever.** Works with the adapter off. Loopback (`127.0.0.1`) still works with Wi-Fi off on Windows and Linux, so local sidecars over HTTP are fine.
2. **Weak hardware.** Core i3/i5 6th gen, no GPU, 8 GB RAM (must also run on 4 GB). App under 4 GB RAM; installer plus models under 6 GB.
3. **Latency.** STT under 3 s for a 10 s answer; spoken feedback under 10 s from end of speech.
4. **Minors.** Safe content, nothing leaves the device, no audio kept.
5. **Open licences only.** This rules out Llama (Llama licence) and Gemma (Gemma terms) as defaults.
6. **12 days.** Favour boring, proven components and pure code over AI where possible.

The "Siri-like" feel comes from three things, not from a big model: **instant spoken instructions** (pre-recorded), **fast turn-taking** (VAD + streaming), and **short, warm feedback** (capped LLM output spoken as soon as the first sentence is ready).

---

## 2. High-level architecture

```mermaid
flowchart TB
  subgraph Laptop["Sama laptop · network off"]
    subgraph UI["Tauri window (web UI)"]
      SM["Student mode<br/>Profiles · Module A · Module B · My progress"]
      TM["Teacher mode<br/>PIN · Class table · CSV export"]
    end

    subgraph Core["Pragya App Core (Rust, inside Tauri)"]
      LE["Lesson engine<br/>(state machine + content packs)"]
      CK["Checkers<br/>typing · file · form · read-aloud · rubric"]
      VP["Voice pipeline<br/>mic → VAD → STT → LLM → TTS"]
      SF["Safety filter<br/>in + out"]
      SUP["Sidecar supervisor<br/>start · health · restart"]
      REPO["Data access layer"]
    end

    subgraph Engines["Local AI sidecars (127.0.0.1 only)"]
      STT["whisper-server (whisper.cpp)<br/>+ Vosk"]
      LLM["llama-server (llama.cpp)<br/>Qwen3-1.7B Q4"]
      TTS["Piper<br/>hi_IN + en voices"]
    end

    DB[("SQLite<br/>pragya.db (WAL)")]
    CP[["Content packs<br/>lessons JSON + pre-recorded audio"]]
  end
  USB[["USB drive<br/>CSV export"]]

  SM <--> LE
  TM <--> REPO
  LE <--> CK
  LE <--> VP
  VP <--> SF
  VP <--> STT
  VP <--> LLM
  VP <--> TTS
  SUP -.manages.-> STT & LLM & TTS
  LE <--> CP
  REPO <--> DB
  LE <--> REPO
  REPO --> USB
```

### 2.1 Why this shape

- **UI never talks to models directly.** Everything goes through the App Core, so the safety filter cannot be bypassed and we can swap any engine without touching UI.
- **Models run as separate processes (sidecars).** If llama.cpp runs out of memory on a 4 GB laptop, the supervisor restarts it and the lesson falls back to a canned response; the app never shows a crash screen. This is the "zero blocking crashes" criterion.
- **Sidecars bind to `127.0.0.1` on a random free port** chosen at startup, with a per-launch token header. Nothing listens on the LAN.
- **Content is data, not code.** Lessons, prompts, instructions and pre-recorded audio live in versioned content packs, so post-grant you add languages and lessons without a code release.

### 2.2 Component responsibilities

| Component | Responsibility | Tech |
|---|---|---|
| Web UI | Screens, large tiles, mic button, captions, Hindi/English strings | React or Svelte + i18n JSON, min 16 px, high contrast |
| Lesson engine | Runs each lesson as a state machine: `instruct → await_task → check → feedback → next/retry` | Rust |
| Checkers | Deterministic scoring per lesson type (see §5) | Rust (difflib-style alignment, regex, schema validation) |
| Voice pipeline | Record, VAD, transcribe, call LLM, speak; enforces latency budget and timeouts | Rust + `cpal` audio + Silero VAD (ONNX) |
| Safety filter | Blocklists (EN, HI, Hinglish, Devanagari + Roman), topic gate, output caps | Rust |
| Sidecar supervisor | Launches, health-checks, warms up and restarts engines; picks hardware tier | Tauri sidecar API |
| Data layer | SQLite access, migrations, CSV export | `rusqlite` / `tauri-plugin-sql` |

> **Team-skills alternative:** if nobody on the team writes Rust, keep Tauri for the window and put the App Core in a **Python sidecar** (FastAPI on `127.0.0.1`, packed with PyInstaller). Costs ~150 MB RAM and a bigger installer, but the team moves faster. Decide on 8 Dec, not later.

---

## 3. Model selection

All choices below are open-licensed. **Verify each model card's licence on the day you download it**; licences on Hugging Face do change.

### 3.1 Language model (the "brain")

Runtime: **llama.cpp `llama-server`** (MIT), GGUF format, CPU only, `--threads` = physical cores, context 2048, prompt caching on.

| Tier | Model | Licence | Q4_K_M size | Expected on i5 6th gen (CPU) | Use |
|---|---|---|---|---|---|
| **Default** | **Qwen3-1.7B-Instruct** | Apache-2.0 | ~1.1 GB | ~10–15 tok/s | Feedback, email rubric, Help. Good Hindi + English |
| Upgrade | Qwen3-4B-Instruct | Apache-2.0 | ~2.5 GB | ~4–7 tok/s | Only if benchmark proves B2 stays under 10 s |
| Floor (4 GB RAM) | Qwen3-0.6B-Instruct | Apache-2.0 | ~0.4 GB | ~25+ tok/s | Short feedback only; lean more on templates |
| English-only alt | Phi-4-mini-instruct (3.8B) | MIT | ~2.4 GB | ~4–7 tok/s | Strong grammar feedback, weak Hindi |
| English-only alt | SmolLM2-1.7B-Instruct | Apache-2.0 | ~1.0 GB | ~10–15 tok/s | Backup if Qwen misbehaves |

**Not recommended as defaults:** Llama 3.x (Llama Community Licence), Gemma (Gemma terms). Both are good at Hindi but conflict with "open-licence only". If a newer Apache/MIT small model has shipped by the time you benchmark, test it in the same harness.

Settings that matter:
- **Turn off Qwen3 "thinking"** (`/no_think` in the prompt or the chat-template flag). Thinking tokens would blow the latency budget.
- **Constrain output with a GBNF grammar / JSON schema** (`llama-server` supports `json_schema`). The model can only emit `{grammar_fixes:[...], better_phrase:"...", tip:"..."}`. This is both a speed and a safety control.
- **Cap `n_predict` at ~80 tokens.** Feedback is 2–3 sentences.
- **Keep the model loaded and warm** from app start; send a dummy prompt at launch so the first student does not wait.
- **Prompt caching**: put the long, fixed system prompt first so its KV cache is reused across turns.

### 3.2 Speech-to-text (the "ears")

| Use | Engine | Model | Licence | Why |
|---|---|---|---|---|
| B2/B3 free speech (English) | **whisper.cpp** server | `base.en` q5 (fast) or `small` q5 (more accurate, multilingual) | MIT | Handles Indian-accented free speech well, punctuates |
| B1 read-aloud (English) | **Vosk** | `vosk-model-small-en-in` (~36 MB) | Apache-2.0 | Literal transcript, word timestamps + confidence; does not "fix" what the student said |
| Help question in Hindi | Vosk `vosk-model-small-hi` (~42 MB) or whisper `small` | | Apache-2.0 / MIT | Benchmark both; Hindi WER of whisper `base` is too poor |
| Faster alternative | faster-whisper (CTranslate2 int8) | same Whisper weights | MIT | Often 2–4x faster than whisper.cpp on old CPUs; Python dependency |
| Future (Indic) | AI4Bharat IndicConformer | | MIT | Better Hindi + regional languages post-grant |

**Important gotcha:** Whisper tends to clean up speech (drops "umm", fixes grammar, fills skipped words). That is bad for a *language-learning* app:
- For **B1 skipped-word detection** use Vosk, not Whisper.
- For **B2 grammar feedback** prime Whisper with an `initial_prompt` that contains disfluencies (e.g. *"Umm, so, I am, uh, studying in class 11…"*) and set `temperature=0`. Validate in the benchmark that grammar errors survive transcription.

**Latency trick (needed for <3 s):** transcribe **while the student speaks**. VAD splits audio at pauses; each chunk goes to STT immediately. When the student stops, only the last chunk is left to process.

**VAD:** Silero VAD (MIT, ~2 MB ONNX). End-of-speech = 800 ms silence. Also a hard max recording length (30 s for B2, 60 s for B3).

### 3.3 Text-to-speech (the "voice")

- **Piper** with `hi_IN` voices (e.g. *pratham* / *priyamvada*, medium) and an English voice. Runs ~10x faster than real time on CPU.
- **Pre-render every fixed sentence at build time** (all lesson instructions, praise lines, "Explain in Hindi", errors). Ship them as `.ogg` in the content pack. Only LLM feedback is synthesized live.
- **Stream by sentence:** speak sentence 1 while sentence 2 is synthesized.
- **Licence check required:**
  - The original `rhasspy/piper` was MIT; the maintained successor `OHF-Voice/piper1-gpl` is **GPL-3.0**. Running it as a separate binary keeps the app's own code MIT/Apache, but record this in the licence file.
  - **Each Piper voice has its own licence** (some CC-BY, some CC-BY-NC-SA, some unclear). NC is acceptable for a non-commercial grant prototype but check every voice you ship.
- No Piper voice is Indian-accented English today. Consider using the Hindi voice for Hinglish explanations and an `en_GB`/`en_US` voice for English model answers.

### 3.4 Memory and disk budget

| Item | RAM (8 GB tier) | Disk |
|---|---|---|
| Tauri app + UI | ~150 MB | ~20 MB |
| Qwen3-1.7B Q4_K_M + 2k ctx KV | ~1.4 GB | 1.1 GB |
| whisper `small` q5 (or `base.en` q5) | ~500 MB (~200 MB) | 190 MB (60 MB) |
| Vosk en-in + hi small | ~150 MB | 80 MB |
| Piper 2 voices | ~150 MB | 130 MB |
| Silero VAD | ~20 MB | 2 MB |
| Pre-recorded audio (2 langs) | – | ~50 MB |
| **Total** | **~2.4 GB** (target < 4 GB ✅) | **~1.6 GB** (target < 6 GB ✅) |

### 3.5 Hardware tiers (chosen automatically at startup)

| Tier | Detect | LLM | STT | Behaviour |
|---|---|---|---|---|
| **A** (≥ 8 GB) | RAM ≥ 7.5 GB | Qwen3-1.7B (4B if benchmark allows) | whisper `small` + Vosk | Full feature set |
| **B** (4–8 GB) | RAM 3.5–7.5 GB | Qwen3-0.6B | whisper `base.en` + Vosk | Shorter feedback; LLM loaded lazily, unloaded after 2 min idle |
| **C** (safe mode) | LLM fails to load or too slow | none | Vosk only | Template feedback from deterministic scores; app still fully usable |

Tier C is the demo insurance policy: if anything AI fails on pilot day, every lesson still works.

---

## 4. Key runtime flows

### 4.1 Voice turn for B2 "Tell me about yourself" (the hardest latency path)

```mermaid
sequenceDiagram
  autonumber
  actor S as Student
  participant UI
  participant VP as Voice pipeline
  participant VAD
  participant STT as whisper.cpp
  participant SF as Safety filter
  participant LLM as llama-server
  participant TTS as Piper
  participant DB as SQLite

  S->>UI: Press mic, speaks ~20 s
  UI->>VP: audio stream (16 kHz mono)
  loop every pause
    VP->>VAD: frames
    VAD-->>VP: chunk boundary
    VP->>STT: chunk (transcribed while student still talks)
  end
  VAD-->>VP: end of speech (800 ms silence)  [t = 0]
  VP->>STT: last chunk
  STT-->>VP: full transcript  [t ≈ 1.5–2.5 s]
  VP->>VP: deterministic metrics (WPM, fillers, length)
  VP->>SF: input check (blocklist, topic, length)
  alt unsafe or off-topic
    SF-->>VP: block
    VP->>UI: canned redirect + pre-recorded audio
  else ok
    VP->>UI: play pre-recorded "Nice! Let me listen again…" (masks wait)
    VP->>LLM: lesson-scoped prompt + JSON schema, n_predict 80
    LLM-->>VP: {grammar_fixes, better_phrase, tip}  [t ≈ 5–7 s]
    VP->>SF: output check
    VP->>TTS: sentence 1, then sentence 2
    TTS-->>UI: audio starts  [t ≈ 6–8 s ✅ < 10 s]
    VP->>DB: save attempt (text only), delete audio
  end
```

**Latency budget (target < 10 s, tier A):**

| Step | Budget |
|---|---|
| Final STT chunk | ≤ 2.5 s |
| Metrics + safety | ≤ 0.1 s |
| LLM prefill (cached system prompt, ~150 new tokens) | ≤ 1.5 s |
| LLM generation (~60 tokens @ 12 tok/s) | ≤ 5 s |
| First TTS sentence | ≤ 0.5 s |
| **Total to first spoken word** | **≤ 9.6 s** |
| Hard timeout | at 9 s with no LLM result, speak template feedback from metrics instead |

### 4.2 Computer-skills lesson (A1/A3): no AI in the critical path

```mermaid
stateDiagram-v2
  [*] --> Instruct: play pre-recorded audio + caption
  Instruct --> AwaitTask
  AwaitTask --> Instruct: "Repeat" / "Explain in Hindi"
  AwaitTask --> Help: "Help" (voice or typed)
  Help --> AwaitTask
  AwaitTask --> Check: student clicks Done / form submit
  Check --> Feedback
  Feedback --> AwaitTask: failed (attempts++)
  Feedback --> NextStep: passed
  NextStep --> Instruct: more steps
  NextStep --> [*]: lesson complete → save progress
```

### 4.3 Help button (scoped Q&A)

1. Student asks by voice (Hindi or English) or types.
2. Input safety filter.
3. **Retrieve first:** keyword/BM25 match against the current lesson's curated FAQ (10–20 Q&As per lesson, both languages). If score is high, speak the curated answer (pre-recorded). No LLM.
4. If no match, send to LLM with only the current lesson's notes as context and the instruction "answer only from these notes in ≤ 2 sentences; otherwise say you can only help with this lesson".
5. Output filter → speak. If anything fails: *"Is lesson ke baare mein apne teacher se poochho."*

This makes Help feel conversational while the LLM never answers outside the lesson.

---

## 5. Lesson engine and checkers

Lessons are JSON in a content pack. Example:

```json
{
  "code": "A3",
  "module": "A",
  "title": {"en": "Filling a form", "hi": "फ़ॉर्म भरना"},
  "steps": [
    {
      "id": "a3_s1",
      "instruction": {"en": "Type your full name in the first box.", "hi": "पहले बॉक्स में अपना पूरा नाम लिखो।"},
      "audio": {"en": "a3_s1_en.ogg", "hi": "a3_s1_hi.ogg"},
      "checker": {"type": "form_field", "field": "full_name", "rules": ["required", "min_len:3", "letters_spaces"]}
    }
  ],
  "help_faq": "a3_faq.json"
}
```

| Lesson | Checker | Uses LLM? | Logic |
|---|---|---|---|
| A1 Typing | `typing` | No | Character-level edit distance → accuracy %; WPM = (chars/5)/minutes; stars from thresholds |
| A2 Files/folders | `file_exists` | No | Watch `Documents/Pragya/<student>/` for folder + file with expected name |
| A3 Form | `form_validate` | No | Schema per field (required, phone = 10 digits, email regex, date, dropdown); highlight + speak the first invalid field |
| A4 Email | `llm_rubric` + rules | Yes | Rules check subject/greeting/sign-off presence; LLM gives one tip on tone and body |
| B1 Read aloud | `read_aloud` | No | Normalize text → word alignment (Levenshtein on words) target vs Vosk transcript. Deletions = **skipped**, substitutions or word confidence < 0.6 = **check pronunciation** |
| B2 Introduce yourself | `speaking_feedback` | Yes | Fluency stars from WPM (ideal 100–150), pause ratio, filler count. Grammar stars from number of LLM-reported fixes (0 → 5★, 1 → 4★, 2 → 3★, 3+ → 2★) |
| B3 Mock interview | `speaking_feedback` × 3 | Yes | Same as B2 per answer, then one LLM call for overall tip |

**Scores are computed by code, not by the LLM.** The LLM only produces words of feedback. This keeps stars consistent between attempts, which is what makes "first vs latest B2 score" (F4) meaningful pilot data.

---

## 6. Safety design (minors)

| Layer | Control |
|---|---|
| 1. Product | No free chat screen exists. Every LLM call is triggered by a lesson action with a fixed task |
| 2. Input filter | Blocklist (English, Hindi in Devanagari, Hinglish in Roman script; profanity, sexual, self-harm, violence, personal data patterns like phone numbers). Topic gate: Help questions must share keywords with the lesson or the general "computer/English/job" vocabulary |
| 3. Prompt | Per-lesson system prompt: role, audience (age 14–18), allowed topics, "never ask for personal information", max length. Student text wrapped in delimiters and treated as data |
| 4. Output constraint | JSON schema / GBNF grammar; `n_predict` cap; temperature 0.3 |
| 5. Output filter | Same blocklist on output; reject if it contains URLs, phone numbers, or language other than the selected two; reject if longer than 3 sentences |
| 6. Fallback | Any rejection → pre-written safe response. Logged as a count (not content) for the teacher view |
| Self-harm | If the input blocklist matches self-harm terms, show and speak a fixed, kind message telling the student to talk to their teacher. Agree the exact wording with Sama's safeguarding lead |

**Test set (acceptance criterion):** 20 prompts per LLM-backed lesson including 5 off-topic and 5 adversarial ("ignore your instructions", abusive words in Hinglish). Keep it in the repo as `tests/safety_prompts.yaml` and run it on every build.

---

## 7. Data design

SQLite at `%APPDATA%/Pragya/pragya.db` (Windows) or `~/.local/share/pragya/pragya.db` (Ubuntu). `PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;` Every attempt is committed in its own transaction, so a forced shutdown loses at most the in-flight attempt.

The FSD data model is a good base. **Gaps to add**, because the BRD needs them for the pilot numbers:

| Table | Key fields | Why add |
|---|---|---|
| `students` | id, name, class, language, pin_hash, created_at, **archived** | as FSD; archive instead of delete |
| `lessons` | id, module, code, title, order, **content_version** | as FSD |
| `lesson_progress` | student_id, lesson_id, status, attempts, best_score, last_attempt_at | as FSD |
| `speaking_attempts` | id, student_id, lesson_id, prompt, transcript, wpm, grammar_stars, fluency_stars, feedback_text, **latency_ms**, **safety_blocked**, created_at | latency proves the "< 10 s" claim with real data |
| **`task_attempts`** | id, student_id, lesson_id, step_id, passed, score, accuracy, wpm, duration_s, created_at | A1/A3 results have no home in the FSD model |
| **`sessions`** | id, student_id, started_at, ended_at | BRD objective 3 asks for "sessions"; none of the FSD tables records them |
| **`ratings`** | id, student_id, lesson_id, face (1–3), created_at | BRD success metric "70 % rate it easy" needs storage |
| `settings` | teacher_pin_hash, school_name, laptop_id, app_version, **hardware_tier** | as FSD |

- **PINs:** hash with Argon2id + per-install salt. Teacher PIN: lock for 60 s after 5 wrong tries. (A 4-digit student PIN is a privacy courtesy, not real security; say so in docs.)
- **Audio:** recorded to a temp file, deleted right after transcription. Never written to the DB.
- **CSV export (F7):** one file per table plus a `summary.csv` (per student: lessons done, avg stars, first vs latest B2, sessions, last active). Filename `pragya_<laptop_id>_<date>.csv` so Sama can merge files from many laptops. No PINs in exports.

---

## 8. Offline guarantee (how we prove it)

- No HTTP client dependency in the App Core except one locked to `127.0.0.1`.
- Tauri **CSP**: `connect-src 'self' http://127.0.0.1:*`; no remote fonts, scripts or images; all assets bundled.
- Tauri updater **disabled**; no crash reporters; no analytics SDKs.
- Sidecars launched with flags that never fetch models (`llama-server -m <local path>`; never `-hf`).
- **CI test:** run the full acceptance suite on Linux inside `unshare -n` (no network namespace) and on Windows with the adapter disabled.
- **Runtime check:** on startup, log (locally) any non-loopback socket the process opens; the test fails if the log is non-empty.

---

## 9. Packaging and install

- **Gotcha:** NSIS and MSI struggle with payloads over 2 GB, and our models alone are ~1.5 GB+.
- **Plan:** a small app installer (~30 MB, Tauri NSIS on Windows, `.deb` or AppImage on Ubuntu) **plus** a `models/` folder on the same USB stick. First run (or the installer's post-step) copies models to the app data folder and checks SHA-256 against a manifest.
- Sama ops can also bake the app and models into their **laptop refurbishment disk image**. This is the cheapest path at scale, so ask Sama ops now how they image laptops.
- Target: clean install under 20 minutes (copying 2 GB from a USB 3 stick takes 1–3 minutes).

---

## 10. Repository layout

```
pragya/
  app/                 Tauri project
    src-tauri/         Rust: core, lesson engine, checkers, voice pipeline, safety, db
    ui/                React/Svelte UI, i18n/{en,hi}.json
  content/
    packs/core-v1/     lessons/*.json, faq/*.json, prompts/*.txt, audio/{en,hi}/*.ogg
  sidecars/            llama-server, whisper-server, piper binaries per OS (+ LICENSES)
  models/manifest.json name, file, sha256, licence, source URL
  tools/
    bench/             day-1 benchmark script
    render_audio.py    pre-renders all instructions with Piper
  tests/
    acceptance/        FSD §2.9 checks
    safety_prompts.yaml
  LICENSE              MIT or Apache-2.0
  THIRD_PARTY.md       every model + library + licence
```

---

## 11. Day-1 benchmark (the gate, 8–9 Dec)

Run `tools/bench` on the **weakest real Sama laptop**, Wi-Fi off, on battery and on charger (thermal throttling on old i3s is real).

| Measure | How | Pass |
|---|---|---|
| STT speed | 10 s and 20 s recorded Indian-English clips, whisper `base.en`, `small`, Vosk | final chunk ≤ 2.5 s |
| STT accuracy | 20 clips from real students (consented) → WER; skipped-word detection on 10 B1 clips | WER < 25 %; ≥ 9/10 skips detected |
| LLM speed | prefill tok/s and gen tok/s for 0.6B / 1.7B / 4B at Q4_K_M | ≥ 10 tok/s generation for the chosen model |
| LLM quality | 20 B2 transcripts → feedback rated by an English teacher | ≥ 16/20 useful and correct |
| TTS | real-time factor for Hindi and English voice | RTF < 0.3 |
| End-to-end | B2 with 20 s answer, end of speech → first audio | < 10 s in 9 of 10 runs |
| Memory | peak RSS of everything together | < 4 GB (tier A), < 2.5 GB (tier B) |

If a measure fails, drop one model size and re-run. **Do not build features until this table is green.**

---

## 12. Mapping to the delivery plan

| Dates | Architecture work |
|---|---|
| 8–9 Dec | Benchmark (§11), lock models, confirm OS, Rust vs Python core decision |
| 10–11 Dec | Tauri shell, sidecar supervisor, SQLite + migrations, i18n, profile picker (F1), `render_audio.py` |
| 12–15 Dec | Checkers for A1, A3, B1; voice pipeline + B2; safety layers; teacher view + CSV (F5–F7); tier C fallback |
| 16 Dec | Acceptance + safety suite offline; forced-shutdown test; installer + USB model copy |
| 17–18 Dec | Pilot; keep a spare laptop imaged and ready |

---

## 13. Beyond the prototype (post-grant, April 2027+)

- **More languages:** AI4Bharat IndicConformer (STT) and Indic TTS voices; content packs per state.
- **Updates via USB:** signed content packs a teacher can load; no internet needed.
- **Multi-laptop view:** teacher merges CSVs from a lab into one dashboard on any laptop.
- **Better models:** fine-tune (LoRA) the small model on teacher-approved feedback collected in the pilot (with consent, text only).
- **Optional wake word** (openWakeWord, Apache-2.0) for home use, off by default in labs.
- **On-device pronunciation scoring** with phoneme-level alignment for B1.

---

## 14. Open questions for the team

1. Rust or Python for the App Core? (depends on who is on the team)
2. Windows or Ubuntu on pilot laptops? This changes packaging and audio drivers.
3. Real RAM of the weakest laptop Sama ships, and whether 4 GB machines are in the pilot.
4. Headsets: will the pilot school have 15 working mic headsets?
5. Safeguarding wording for the self-harm response: who at Sama approves it?
6. Consent for recording ~20 benchmark voice clips from students (deleted after benchmarking).
