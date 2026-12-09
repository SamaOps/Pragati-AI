# Pragya AI: Model Selection and Voice Design (Pilot, Windows)

8 Dec 2026 · Draft for the team · Goes with [ARCHITECTURE.md](../ARCHITECTURE.md)

**Who this is for:** the team. It answers four questions:
1. Which free, offline, multilingual models do we use for the pilot?
2. Why is Ollama slow on the 4 GB laptop, and how do we fix it?
3. How do Siri-style assistants handle voice and commands, and what do we copy?
4. How do we stop wrong answers from reaching students?

> **"AI Labs" files:** the team note says to keep the STT and TTS files from "AI Labs" ready. I've assumed this means Indian speech models such as AI4Bharat's (IndicConformer for speech-to-text, Indic TTS voices). The design below is **pluggable**: any STT or TTS model the team receives drops into the same slot. Please confirm what those files are.

---

## 1. Recommendation at a glance

| Slot | Pilot pick | Size on disk | Licence | Backup |
|---|---|---|---|---|
| **Language model** | **Qwen2.5-1.5B-Instruct, GGUF Q4_K_M** | ~1.0 GB | Apache-2.0 | Qwen3-1.7B (thinking off), Llama-3.2-1B-Instruct, Qwen2.5-0.5B (floor) |
| **LLM runtime** | **llama.cpp `llama-server`** (replace Ollama) | ~30 MB | MIT | Ollama with the fixes in §3 |
| **Speech-to-text: English** | **faster-whisper `base.en` int8** | ~75 MB | MIT | Vosk `small-en-in` (Indian English, 36 MB) |
| **Speech-to-text: Hindi** | **AI4Bharat IndicConformer (Hindi), ONNX int8** | ~150 MB | MIT (gated download) | Whisper-small Hindi fine-tune; Vosk `small-hi` (42 MB) |
| **Speech-to-text: read-aloud (B1)** | **Vosk `small-en-in`** | 36 MB | Apache-2.0 | – |
| **Voice activity detection** | **Silero VAD** | 2 MB | MIT | WebRTC VAD |
| **Text-to-speech** | **Windows built-in voices** (Microsoft *Heera* en-IN, *Kalpana* hi-IN) for the pilot, **Piper `hi_IN`** as the cross-platform engine | 0 MB / ~60 MB per voice | Free with Windows / MIT code, per-voice licence | AI4Bharat Indic TTS |
| **Command matching** | **Local phrase matcher** (no AI), Hindi + English + Hinglish | <1 MB | ours | – |

**Bottom line:** for 4 GB Windows laptops, use **Qwen2.5-1.5B-Instruct Q4_K_M on `llama-server`**. Load it once at app start and never unload it. Use it only for feedback sentences and scoped Help answers. Run the benchmark kit in [`bench/`](../bench/README.md) on the real laptop before locking this; it compares the backups automatically.

---

## 2. Language model: options compared

All are free to use. "Open" means an OSI-style licence (Apache/MIT), which the Pragati call prefers.

| Model | Params | Q4 size | Hindi | Licence | Fits 4 GB? | Verdict |
|---|---|---|---|---|---|---|
| **Qwen2.5-1.5B-Instruct** | 1.5B | ~1.0 GB | Yes, one of its 29 listed languages | Apache-2.0 (open) | ✅ | **Pilot default.** No "thinking" mode to manage; team already considered it |
| Qwen3-1.7B | 1.7B | ~1.1 GB | Yes (Qwen states broad multilingual coverage) | Apache-2.0 (open) | ✅ | **Challenger.** Must turn thinking off (`/no_think`), or it wastes seconds |
| Llama-3.2-1B-Instruct | 1.2B | ~0.8 GB | **Officially supported** (8 languages incl. Hindi) | Llama Community Licence (free, not OSI) | ✅ | **Challenger.** Fastest; weaker reasoning; licence is "free" but not "open" |
| Qwen2.5-0.5B-Instruct | 0.5B | ~0.4 GB | Basic | Apache-2.0 | ✅✅ | **Floor** if the laptop is very slow. Short feedback only |
| Llama-3.2-3B-Instruct | 3.2B | ~2.0 GB | Official | Llama licence | ⚠️ too tight | 8 GB laptops only |
| Qwen3-4B / Phi-4-mini | ~4B | ~2.5 GB | Qwen yes / Phi weak | Apache / MIT | ❌ | 8 GB laptops only |
| Gemma 3n E2B | ~5B (2B effective) | ~3 GB | Yes | Gemma terms | ❌ | Guides put it at ~6 GB RAM minimum |
| Sarvam-1 (2B) | 2B | ~1.3 GB | **Best for Indic** | Unclear (sources disagree) | ✅ | **Not usable as-is:** it is a base model, not chat-tuned. Watch for an instruct version |

**Why not "the best Hindi model"?** In our design the LLM writes only short feedback, and most of it is about English answers. Hindi output is limited to one-line explanations. Fixed Hindi instructions are pre-written by people and pre-recorded, so they are perfect regardless of model.

### Expected speed (to be confirmed by the benchmark)

Published CPU tests of 1.5B Q4_K_M models range from ~10 tok/s (weak i5, LM Studio) to ~28–40 tok/s (8th-gen i5, llama.cpp). On a 6th-gen i3/i5 with 4 GB, plan for **~8–15 tok/s**. Our feedback is about 60 tokens, so **4–8 s** of generation. That fits the 10 s budget only if the system prompt is cached (§3) and the first sentence is spoken while the rest is generated.

---

## 3. Why Ollama is slow on the 4 GB laptop, and the fixes

The team saw **~1 min warm-up** and **~5 s before the first word**. These are two separate problems.

### 3.1 One-minute warm-up = loading the model from a slow disk into tight RAM

Likely causes, most likely first:
1. **Hard disk, not SSD.** Refurbished laptops often have HDDs. Reading 1 GB at 30–60 MB/s takes 20–40 s. A second launch is fast because Windows caches the file.
2. **4 GB RAM with Windows using ~2.5 GB.** The model pushes other things to the page file, so loading thrashes the disk.
3. **Windows Defender scans the 1 GB model file** on first open.
4. **Ollama unloads the model after 5 minutes idle** (the default), so students hit the cold start again and again.

Fixes:
- **Load once, at app start, behind the welcome screen**, then never unload (`llama-server` keeps it loaded; for Ollama set `OLLAMA_KEEP_ALIVE=-1`).
- **Show a friendly "Pragya is waking up" animation** while it loads. Students pick their profile during this time, which hides 20–30 s.
- **Add a Defender exclusion** for the models folder in the installer (an admin step Sama ops already do during imaging).
- **Close other apps in pilot laptops**; disable auto-start bloat in the Sama disk image.
- **Ask Sama ops if pilot laptops have SSDs.** An SSD (even a cheap 120 GB one) is the single biggest fix.

### 3.2 Five seconds to first word = re-reading the whole prompt every time

Every request makes the model read ("prefill") the full system prompt again. On a slow CPU, a 400-token prompt can take 3–5 s.

Fixes:
- **Use `llama-server` with prompt caching** (`"cache_prompt": true`) and **put the fixed system prompt first**, the student's answer last. Only the new tokens are processed.
- **Warm the cache at start-up:** send one dummy request per lesson prompt while the welcome screen shows.
- **Keep system prompts short:** under 150 tokens. Lesson rules live in code, not in the prompt.
- **Small context:** `-c 1024`. Ollama allocates memory for the full context up front (2048–4096 by default), which wastes RAM on a 4 GB machine.
- **Threads = physical cores** (`-t 2` on a dual-core i3, `-t 4` on an i5).
- **Stream the answer** and start speaking at the first full sentence.

### 3.3 Why `llama-server` instead of Ollama

Ollama is a friendly wrapper around the same llama.cpp engine. For a kiosk-style app, `llama-server` is better: one ~30 MB .exe, no background service, no auto-updates, full control over cache, threads, context and JSON-schema output. It also has an OpenAI-compatible API, so code written for Ollama's OpenAI endpoint works unchanged.

Start command for the pilot:

```bat
llama-server.exe -m models\qwen2.5-1.5b-instruct-q4_k_m.gguf ^
  --host 127.0.0.1 --port 8081 -c 1024 -t 4 -np 1 ^
  --cache-reuse 256 --no-webui
```

---

## 4. Speech engines for Windows

### 4.1 Speech-to-text

| Need | Pick | Why |
|---|---|---|
| English free speech (B2 "Tell me about yourself") | faster-whisper `base.en` int8 | Good with Indian accents; fast on CPU; punctuates |
| Read-aloud (B1) | Vosk `small-en-in` | Writes down exactly what was said, with per-word confidence, so skipped words show up. Whisper tends to "fix" speech and would hide mistakes |
| Hindi (Help questions, "Explain in Hindi") | IndicConformer Hindi ONNX int8 | Stock Whisper-small scores ~67 % word error on Hindi (FLEURS); Hindi-specific models score ~9–17 % |
| Commands ("repeat", "next", "dobara bolo") | Vosk with a **restricted phrase list** | Recognises only our ~40 command phrases; very fast and very accurate |

**Gotcha:** the official IndicConformer download on Hugging Face needs a login and accepting conditions. Download it on an online machine once, put it in `models/`, and ship it on the USB stick.

### 4.2 Text-to-speech

- **Pilot (Windows): use the built-in Microsoft voices.** Windows 10/11 has offline *Microsoft Heera* (English, India) and *Kalpana* (Hindi) voices once the language pack is installed. They are free, need zero setup in the app, and give **Indian-accented English**, which Piper does not have. Add the Hindi and English (India) speech packs to the Sama disk image.
- **Avoid "Online (Natural)" voices** in Edge/WebView2: they need the internet.
- **Piper `hi_IN` voices** (e.g. *rohan*, *pratham*) are the cross-platform option. Check each voice's licence: *pratham*'s dataset is CC BY-NC-SA 4.0, which is fine for a non-commercial pilot but not for commercial use. The maintained Piper code (`piper1-gpl`) is GPL-3.0; run it as a separate program.
- **Pre-record every fixed sentence** (instructions, praise, error messages) at build time. Only live feedback is synthesised during a lesson.

---

## 5. How Siri-style assistants handle voice, and what we copy

What the published research says about Siri:
- A **tiny always-on detector** listens only for "Hey Siri". It scores each audio frame with a small neural network. A second, more precise checker confirms it, and the device is personalised to the owner's voice to cut false triggers.
- **Most of Siri's understanding happens in the cloud** (main speech recognition and language interpretation). Only the trigger runs on the device.
- **Endpointing** (knowing when the person has finished) is hard in noisy, far-field rooms, and recognition degrades when other people are talking.

Open-source offline assistants (Rhasspy, Home Assistant "Assist") add one more key idea: **match known commands locally first, with simple phrase templates (Hassil), and only send unknown requests to a bigger engine.**

"Jarvis"-style desktop assistants are built from the same four stages: trigger → speech-to-text → understand → speak.

### What Pragya copies, and what it changes for a school lab

| Siri-style feature | Pragya design | Why |
|---|---|---|
| Wake word "Hey Siri" | **Big mic button + Space bar (push-to-talk).** Optional wake word "Pragya" later, off in labs | 30 students in one room trigger each other; no always-on mic around minors |
| Endpointing | **Silero VAD with 1.2 s silence** (longer than adults), hard cap 30 s | Students pause to think; we must not cut them off |
| Local command matching first | **Two-path understanding (below)** | Commands answer in under 0.5 s and never touch the LLM |
| Earcons + orb animation | **Clear states:** chime + glowing orb for Listening, dots for Thinking, waves for Speaking | First-time users need to know when to talk |
| Confirm when unsure | If speech confidence is low: *"Sorry, I didn't catch that. Try again, or type it."* | Never act on a bad transcript |
| Stop / interrupt | **Tap the orb or press Esc to stop talking** | Simple barge-in without echo cancellation |

### Two-path understanding (the core of the "assistant" feel)

```mermaid
flowchart LR
  A[Student speaks or types] --> B[Speech-to-text]
  B --> C{Matches a known command?<br/>~40 phrases × Hindi/English/Hinglish}
  C -- yes --> D[Do it instantly<br/>repeat · next · back · Hindi/English · help · stop · home]
  C -- no --> E{Safety + topic check}
  E -- fail --> F[Kind fixed reply<br/>'I can help with this lesson']
  E -- pass --> G{Lesson FAQ match?}
  G -- yes --> H[Speak curated answer]
  G -- no --> I[LLM, lesson-scoped,<br/>JSON output, 2 sentences max]
  I --> J[Output check] --> K[Speak + show caption]
```

Example command phrases (the prototype includes a working version of this matcher):

| Intent | English | Hindi / Hinglish |
|---|---|---|
| repeat | repeat, say again, once more | dobara bolo, phir se, फिर से बोलो |
| next | next, done, I finished, go ahead | aage, ho gaya, अगला |
| back | back, previous | peeche, wapas |
| hindi | explain in Hindi, Hindi please | hindi mein batao, हिंदी में समझाओ |
| english | in English | english mein |
| help | help, I don't understand, what do I do | madad, samajh nahi aaya, मदद |
| home | go home, main menu | ghar, home par jao |
| stop | stop, quiet | ruko, chup, बस |

---

## 6. Handling inaccurate responses

The team asked how we manage wrong answers. The answer is to **give the LLM as little power as possible**:

1. **The LLM never decides right or wrong.** Typing accuracy, form validation, skipped words, file checks and star scores are all computed by code. The LLM only writes the encouraging words.
2. **Fixed output shape.** `llama-server` is given a JSON schema: `{ "praise": str, "fix": str, "better_phrase": str }`. Anything else is rejected.
3. **Check the output against the input.** For grammar fixes, the "wrong" phrase must actually appear in the student's transcript; otherwise drop the fix. This catches most made-up corrections.
4. **Length and language checks:** at most 3 sentences, only Hindi/English characters, no numbers/URLs/phone numbers.
5. **Template fallback:** if the LLM is slow (>9 s), fails a check, or crashes, speak a template built from the scores ("Good pace! You spoke 112 words a minute. Try using full sentences."). The student never sees an error.
6. **Measure it:** the benchmark kit scores every model on these checks with a fixed test set, so we pick the model with the fewest bad outputs, not the one that sounds smartest.
7. **Teacher sees counts, not content:** how many responses fell back to templates, per lesson. A high count flags a prompt to fix.

---

## 7. Decision checklist for 8–9 Dec

- [ ] Confirm the pilot laptops: RAM, SSD or HDD, Windows version, Hindi language pack installed?
- [ ] Confirm what the "AI Labs" STT/TTS files are.
- [ ] Run `bench/llm_bench.py` on the weakest laptop with the four candidate models.
- [ ] Run `bench/stt_bench.py` on 10 English and 10 Hindi student clips (with consent; delete afterwards).
- [ ] Lock the model if: generation ≥ 8 tok/s, first token ≤ 2 s with cache, task checks pass ≥ 90 %, peak RAM leaves ≥ 600 MB free.

---

## Sources

- Small offline LLM guides: [Hugging Face blog](https://huggingface.co/blog/daya-shankar/open-source-llm-models-to-run-locally), [Popular AI: CPU-only LLMs 2026](https://www.popularai.org/p/best-cpu-only-local-llm-2026), [PremAI](https://www.premai.io/blog/best-lightweight-language-models-worth-running/), [Codersera](https://codersera.com/blog/best-small-llms-to-run-locally-a-comprehensive-guide/), [Turing Post](https://www.turingpost.com/p/slmslist)
- Qwen2.5-1.5B Hindi / Apache-2.0 (community card): [featherless.ai](https://featherless.ai/models/5ivatej/qwen2.5-1.5B-india-finetuned)
- Llama 3.2 1B official Hindi support: [arXiv 2507.11230](https://arxiv.org/pdf/2507.11230)
- Qwen3-0.6B vs Hindi-specific small model: [arXiv 2603.03508](https://arxiv.org/html/2603.03508v1)
- Sarvam-1: [model card](https://huggingface.co/sarvamai/sarvam-1), [Sarvam blog](https://www.sarvam.ai/blogs/sarvam-1), [AIKosh listing](https://aikosh.indiaai.gov.in/home/models/details/sarvam1.html)
- CPU speed data: [dev.to: 5 small LLMs on a weak i5](https://dev.to/ymir/how-i-tested-5-small-llms-on-a-weak-pc-intel-i5-no-gpu-and-found-a-winner-55cm), [It's FOSS: LLMs without GPU](https://itsfoss.com/testing-local-llms-without-gpu), [llama.cpp on legacy hardware](https://www.mgroeber.de/benchmarking-llamacpp-on-legacy-hardware-2.html)
- Ollama slowness: [Ollama FAQ](https://docs.ollama.com/faq), [Windows Central](https://www.windowscentral.com/artificial-intelligence/mistake-with-ollama-on-windows-sucked-away-performance), [dev.to: Ollama reloading](https://dev.to/jovan_chan_9500711396d4e6/ollama-keeps-reloading-the-model-fix-vram-unloading-cold-starts-and-model-swapping-2026-25b7), [localaimaster: stuck loading](https://localaimaster.com/blog/ollama-stuck-loading-model)
- IndicConformer: [AI4Bharat GitHub](https://github.com/AI4Bharat/IndicConformerASR), [Hindi ONNX export](https://huggingface.co/OpenVoiceOS/ai4bharat-indicconformer-hi-onnx), [indic-asr-onnx](https://pypi.org/project/indic-asr-onnx/), [gated official model](https://huggingface.co/ai4bharat/indicconformer_stt_hi_hybrid_ctc_rnnt_large), [Hindi CPU eval](https://huggingface.co/Abhay-Verma031/indic-conformer-600m)
- Whisper Hindi accuracy: [Collabora whisper-small-hindi](https://huggingface.co/collabora/whisper-small-hindi/blob/main/README.md?code=true), [vasista22 whisper-hindi-small](https://huggingface.co/vasista22/whisper-hindi-small), [whisper.cpp Hindi quality issue](https://huggingface.co/vasista22/whisper-hindi-large-v2/discussions/6)
- Piper Hindi voices and licence: [AUR piper-voices-hi-in](https://aur.archlinux.org/packages/piper-voices-hi-in), [pronoobie/piper-voices-hindi](https://huggingface.co/pronoobie/piper-voices-hindi), [piper1-gpl mirror](https://gitee.com/vhow/piper1-gpl), [piper-tts on PyPI](https://pypi.org/project/piper-tts/)
- sherpa-onnx (Windows, VAD, keyword spotting, Piper): [GitHub](https://github.com/k2-fsa/sherpa-onnx), [docs](https://k2-fsa.github.io/sherpa/onnx/)
- Siri: [Hey Siri voice trigger](https://machinelearning.apple.com/research/hey-siri), [Voice trigger system](https://machinelearning.apple.com/research/voice-trigger), [Personalized Hey Siri](https://machinelearning.apple.com/research/personalized-hey-siri), [Siri on HomePod far-field](https://machinelearning.apple.com/2018/12/03/optimizing-siri-on-homepod-in-far-field-settings.html)
- Local-first intent matching: [Hassil](https://github.com/home-assistant/hassil), [Rhasspy intent recognition](https://rhasspy.readthedocs.io/en/latest/intent-recognition/), [Assist Canonicalizer](https://community.home-assistant.io/t/assist-canonicalizer-enhance-assist-intent-recognition-accuracy-by-integrating-a-multi-signal-lexical-ranking-engine/1014170)
