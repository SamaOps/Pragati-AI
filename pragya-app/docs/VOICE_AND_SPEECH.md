# Pragati's voice, listening and answers: what is inside, and is it ready for the pilot?

Last checked: 8 December 2026, on a Mac. The Windows laptops are not tested yet.

## At a glance

| Part | What we use | Licence | Installed | Tested | Ready for the pilot? |
|---|---|---|---|---|---|
| **Speaking (TTS)** | **Kokoro-82M v1.0**, int8 ONNX (92 MB) + `voices-v1.0.bin` (28 MB), voice `hf_alpha` (Hindi, female), via `kokoro-onnx` 0.6.1 | Model: Apache-2.0. kokoro-onnx: MIT. **Pronunciation step: espeak-ng + phonemizer, GPL-3.0** (see below) | Yes (`models/tts/kokoro`, `.venv`) | Yes: Hindi and English, 1.6–2.6 s for two sentences on a Mac (including loading the model) | **Yes**, after a speed test on a 4 GB laptop |
| Recorded sentences | The same Kokoro voice, about 1,000 per language, Ogg Opus 32 kbps | Our own recordings | Yes (`ui/audio`, about 30 MB) | Yes: play in the app, and the word-by-word caption works | Yes |
| Fallback voice | Windows voices: Swara / Kalpana (Hindi), Neerja / Heera (English, India) | Part of Windows | On the laptops | No | Only as a backup |
| **Listening (STT)** | **Vosk 0.3.45** with `vosk-model-small-hi-0.22` (42 MB) and `vosk-model-small-en-in-0.4` (36 MB) | Apache-2.0 (code and both models) | **No** (needs your OK to download) | **No** | Not until tested with students' voices (see below) |
| **Answers** | About 100 checked answers (`ui/content/faq.json`) + an idea-based matcher (`ui/js/qa.js`, `pragya/qa.py`) | Our own | Yes | Yes: 111 student-style questions pass, Hindi, Hinglish and English | **Yes** for laptop questions |
| AI model (optional) | Qwen2.5-1.5B-Instruct Q4_K_M (about 1 GB) via llama.cpp `llama-server` | Apache-2.0 (model), MIT (llama.cpp) | **No** (needs your OK to download) | No | Optional: only for questions the answer bank does not cover |

## Speaking: one voice

Pragati always speaks with Kokoro `hf_alpha`:

- Fixed sentences play from the recordings.
- Sentences with a name or a score are made live by Kokoro.
- Recordings are used only when `ui/audio/manifest.json` says they were made with the same voice that speaks live.
- Only one window talks at a time. When the lessons window is open, the floating helper does not greet.

If Kokoro fails on a laptop, every message uses one Windows voice instead. The two are never mixed.

**Licence note (important for giving the app away).** Kokoro turns text into sounds with **espeak-ng** (GPL-3.0). The `phonemizer` package that kokoro-onnx installs is also GPL-3.0. Using and giving away the app for free is allowed. When we hand out copies we must:

1. include the GPL licence text;
2. offer the source code of those parts;
3. preferably publish Pragati's own code under an open licence that works with the GPL (for example GPL-3.0).

If that is not acceptable, there is another option: ship only recorded audio and use the Windows voice for names. The recordings themselves are not affected by the GPL.

**Still to check on a real laptop:**
- How long live speech takes on a 4 GB Windows laptop. The target is under 2 seconds per sentence.
- How much memory Kokoro uses (about 300–400 MB expected).

## Listening: is Vosk good enough?

Vosk is small (about 80 MB for both languages), fully offline and fast on old laptops. That is why we chose it. What to expect:

- **Commands and lesson answers** ("नोटपैड खोलो", "next", "start", choosing an option). The app gives Vosk the short list of phrases that make sense on the current screen. This works well even with the small models.
- **Free questions** ("folder kaise banate hain"). The small Hindi model makes more mistakes on children's voices, Hinglish and noisy classrooms. The answer matcher helps: it only needs the key ideas ("folder" + "banate"), not every word. Students can always type, or tap the "did you mean" and topic buttons.

**Before the pilot:**
1. Download Vosk and the two models.
2. Record 10 students per language saying 20 commands and 10 questions.
3. Measure how many were understood.

If free-question accuracy is below about 70%, try the larger Vosk Hindi model (`vosk-model-hi-0.22`, 1.5 GB, more accurate but heavy) or AI4Bharat's IndicConformer Hindi model (MIT) on a few laptops before deciding.

## Answers: how a student's question is handled

1. **Safety first.** Self-harm, blocked and personal-information words get the safe replies from `safety.json`.
2. **Answer bank.**
   - Words in Hindi, Hinglish and English are mapped to ideas, for example "banate / बनाते / make" → make.
   - The best-matching answer wins. Rarer ideas count more.
   - Answers that need a specific idea are skipped without it.
   - Close runners-up become "did you mean…?" buttons.
3. **AI model (if installed).** It gets Pragati's related answers as facts, gives at most 2 short sentences, and its reply is safety-checked. If it is not sure, it gives the "I don't know" reply.
4. **Unknown.** "I know about laptops and computers. Try asking me one of these…" with four popular topics as buttons.

**Answers are interactive:**
- **Show me** opens the lesson.
- **Show me on my laptop** starts the desktop walkthrough.
- **Ask another** opens the microphone.
- After a spoken answer, Pragati listens once more for a follow-up.
- The desktop helper offers "Shall I show you on your laptop?" and starts the guide on "yes".

**To add or fix an answer:** edit `ui/content/faq.json`, add the question to `tests/qa_cases.json`, and run
`python -m unittest discover -s tests`. Then record the new sentences:
`python tools/prerender_audio.py --engine kokoro` (only new sentences are recorded).
