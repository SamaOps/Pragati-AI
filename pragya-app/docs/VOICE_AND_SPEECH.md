# Sama Didi (earlier: AI Didi, Computer Didi): Voice, Listening & Answer Pipeline

*Updated to reflect the live pilot stack in `pragya-app/`.*

## At a Glance

| Part | What We Use | Licence | Where It Lives |
|---|---|---|---|
| **Speaking (TTS)** | **SwaraVoice** (`Piper-WASM` offline): `hi_IN-priyamvada-medium.onnx` (Hindi) + `Indian_accent_1.onnx` (Indian English) | MIT | `ui/swara-voice/` (bundled in installer) |
| **Voice Fallbacks** | Pre-recorded Didi lines (`ui/audio/`) → SwaraVoice → Windows SAPI (`speechSynthesis`) | App / MIT / Windows | `ui/js/voice.js`, `pragya/tts.py` |
| **Listening (STT)** | **Silero VAD** (`silero_vad.onnx`) + **Whisper-small** (`faster-whisper` int8) + **Vosk** (`vosk-model-small-hi-0.22`, `en-in-0.4`) + noise/echo filter | MIT / Apache-2.0 | `pragya/stt.py`, `pragya/vad.py`, `models/` |
| **Checked Answers** | **272** curated answers (`114` in `faq.json` + `158` in `school.json`) + **283** Class 5–12 syllabus cards (`syllabus.json`) + synced `didi_answers` | Own content | `ui/content/`, `pragya/qa.py`, `syllabus.py`, `answers.py` |
| **Local AI Model** | **Gemma 4 E2B-it (`Q4_0`)** on 8 GB RAM laptops · **Qwen 2.5 1.5B (`Q4_K_M`)** on 4 GB RAM, via `llama.cpp` (`llama-server.exe` / `llama-cpp-python`) | Apache-2.0 / MIT | `models/llm/`, `bin/llama/`, `pragya/llm.py` |

---

## Speaking: SwaraVoice (100% Offline, MIT)

- **Primary Voice:** **SwaraVoice** runs locally in Edge WebView2 via Piper-WASM using bundled Indian Hindi and Indian-accented English `.onnx` models (`ui/swara-voice/`).
- **Consistent Pronunciation:** Technical English words inside Hindi sentences are normalized (e.g., `Control` → `कंट्रोल` or spoken with the English voice via `«...»` segments) in `ui/js/voice.js`.
- **Single-Speaker Rule:** Only one window speaks at a time; if SwaraVoice fails to start on an older machine, `voice.js` falls back cleanly to Windows SAPI voices.
- **Several cores:** `main.py` sends the two cross-origin isolation headers, so the voice engine uses up to 4 cores (`voiceThreads` in `swaraVoice.js`); it goes back to one if that fails.
- **Said once, kept:** finished sentences are stored in `voice-cache` in the data folder (`voicecache.py`, at most 120 MB, oldest dropped first), so the greeting and lessons start at once, also after a restart.
- **Words follow the sound:** the caption beside her face shows each word as it is said (`setCaption` in `voice.js`). In the helper's chat the whole message is there at once, and the caption goes away when she is quiet. If the sound is later than 2.5 s the words show faintly; with the voice off they show at once.

---

## Listening: Silero VAD + Whisper-small + Vosk

1. **Silero VAD (`vad.py`)** detects speech boundaries in `16 kHz` microphone audio and filters out classroom background noise.
2. **Whisper-small (`faster-whisper` int8)** performs primary Hindi, English, and Hinglish transcription.
3. **Vosk (`stt.py`)** provides live partial captions, wake-word detection, and a fast constrained-grammar fallback for screen commands.
4. **Classroom Noise & Echo Filter (`stt.py`)** drops Whisper hint-word echoes and non-question classroom chatter; after two missed voice attempts, Didi offers on-screen typing.
5. **Short window (`_short_window` in `stt.py`)**: Whisper reads the child's words plus 4 to 10 s of silence (set by this laptop's measured speed), not 30 s, and the same reading serves the second language.

---

## Answers: Seven-Stage Pipeline (≤ 15 s)

1. **Input Safety Check (`safety.py`):** Blocks harmful queries; self-harm phrases trigger a caring reply pointing to a teacher or trusted adult.
2. **Small Talk & Commands (`chat.py`, `agent/brain.py`):** Handles greetings, feelings, and deterministic desktop actions.
3. **Checked Answer Bank (`faq.json`, `school.json`):** 272 curated answers matched with phonetic/sound-alike folding (`fold`, `fold_kb`) so misheard Hindi ASR still resolves accurately.
4. **Class-Scoped Syllabus (`syllabus.py`):** Matches against the student's own class (Classes 5–12, 61 units / 283 cards).
5. **Team-Approved Field Answers (`answers.py`):** Verified Hindi & English answers synced from `sync-backend` (`GET /answers`).
6. **Local Open Model (`llm.py`):** Runs `llama.cpp` (thinking disabled for ≤ 15 s speed), grounded in matched facts, with per-student/per-screen isolated memory (`ai_memory.py`).
7. **Output Safety & Question Logging:** Output passes `Safety` checks; unanswered questions are PII-scrubbed and queued for team review (`didi_questions`).
