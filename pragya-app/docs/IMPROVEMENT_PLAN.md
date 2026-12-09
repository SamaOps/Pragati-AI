# Pragati: what to fix and improve (review, 9 Dec 2026)

Scope: the whole `Pragati AI/` folder: `pragya-app/` (the app), `ARCHITECTURE.md`, `docs/` and `bench/`.
Goal of the review: a student who has **never touched a laptop** should be able to talk to Pragati
like a patient elder sister, in simple Hindi or English, and actually understand.

The short version: today Pragati **reads prepared lines aloud**. She does not check whether the
child understood, cannot explain the same thing in a simpler way, mishears short answers, and
the AI model that could do this is not switched on. Most fixes are in how the app uses what it
already has, not in buying a bigger model.

## Status (9 Dec, end of day)

Done and tested (`tests/test_conversation.py`, plus a click-through in the preview):
- Renamed to **Pragati** everywhere a child sees or hears it (UI, answers, lessons, prompts, wake word,
  `Pragati.exe`). The hidden data folder keeps its old name so pilot data is kept; `Documents\Pragya` is
  moved to `Documents\Pragati` on first start.
- **V1 fixed**: English words in Hindi are respelled for the voice (`ui/content/pronounce.json`), the
  `(en)/(hi)` marks are removed, and each Hindi sentence is spoken as one piece; full stops (।) pause.
- **Explain again**: all 102 answers and all 65 lesson steps have `simple` and `example` versions
  (Hindi + English, plain words), plus an easier `hint2` for every quiz. 45 answers and 27 lesson lines
  were rewritten into plain, one-action sentences. A test fails if a book word comes back.
- **New voice commands**: समझ नहीं आया, example दो, पता नहीं, थक गया, अब क्या करूँ, पिछला पाठ,
  क्या पूछूँ, "<name> वाला पाठ खोलो", "level 3". Questions with क्या/कैसे are no longer taken as commands.
- **Two-way lessons**: "समझ आया?" with hands-free listening; हाँ/नहीं handled; spoken help.
- **Desktop helper**: "समझ नहीं आया" / "example दो" re-explain the last answer.
- **AI**: new tutor prompt (grounded, simple-word rules, JSON say+check, few-shot). Checked answers are
  never rewritten by the model. The model may speak to children only with `"ai_teaching": true`; it is off,
  because the Qwen2.5-1.5B on disk produced broken Hindi in the test.
- **Listening**: second pass with known words; ज़/ज spellings treated as equal.

Still open (needs downloads or real children): a better small model (Gemma 4 E2B / Qwen3.5-2B benchmark),
IndicConformer for Hindi questions, Indic Parler-TTS recordings for Indian-English, a 10-student
listening test, and one shared command brain for both windows.

---

## 1. What was wrong (found in the code, with proof)

### Voice (what she says)

| # | Problem | Proof | Effect on a child |
|---|---|---|---|
| V1 | **English words inside Hindi sentences come out garbled.** The speech engine marks the switch with `(en)` and `(hi)` and those marks are spoken as sounds. | `Control और S दबाओ` → phonemes `(en)kəntɹˈəʊl(hi) ɔːɾ (en)ˈɛs(hi)…`. **78 of 233** Hindi lines contain English words (Enter ×15, Control ×14, Start, Windows, Shift, Notepad…). | Strange syllables in the middle of instructions; English words in a British accent, not Indian. |
| V2 | **English is not in an Indian accent.** Kokoro's English uses American (`en-us`) or British pronunciation rules. | `tts.py` passes `en-us` for English. | Sounds foreign to students and teachers. |
| V3 | **She says her name wrong: "Pragya", not "Pragati".** | "प्रज्ञा/Pragya" appeared in 20 files (core.js ×12, screens.js ×11, orb.js ×7, faq.json ×7, index.html ×6 …) and in the recorded audio. | Wrong identity. Needs text changes *and* re-recording those clips. **Done 9 Dec.** |
| V4 | "Say again" repeats **the exact same words**. There is no simpler version and no example. | `CMD.repeat` replays `S.lastSay`. | A child who did not understand hears the same thing again and still does not understand. |

### Listening (what she hears)

| # | Problem | Proof |
|---|---|---|
| L1 | In the preview, listening was **off**: the server started before Vosk was installed, so tapping Pragati opened a typing box. | **Fixed today**: server restarted; `boot().stt.available = true` (hi + en). |
| L2 | **Short answers and single words are often misheard** by the small Vosk models. | Synthetic test, 203 spoken titles: only 60% of Hindi and 64% of English understood. |
| L3 | Push-to-talk only: the child must **tap before every answer**, even right after Pragati asks a question in a lesson. | `P.listen` is only called on tap, F2, or after a free-question answer. Quiz steps never listen on their own. |
| L4 | No live words on screen while the child speaks in the browser version (`onPartial` goes to a window that doesn't exist in preview). | `Api.listen → self._js(...)`. |

**Done today for L2:** a second listening pass. If the first result makes no sense, the same
recording is heard again with only the words Pragati knows (answer-bank + command words). Also
ज़/ज, फ़/फ spellings are now treated as the same. Result on the same test: Hindi 60% → **79%**,
English 64% → 71%, full Hindi questions 10/11 → **11/11**. This was measured with a synthetic voice,
not children, so the real numbers will be lower until we test in a class.

### Conversation (does it feel like talking to a teacher?)

Real phrases tested against the command matcher (`ui/content/intents.json` + `P.matchIntent`):

| Child says | What happens now | What a teacher would do |
|---|---|---|
| "मुझे समझ नहीं आया" | opens the **typing box** (`help`) | explain this step again, simpler, with an example |
| "phir se samjhao" | repeats the same sentence | explain differently |
| "aasan bhasha mein batao" / "example do" | not understood | simpler words / a daily-life example |
| "mujhe nahi pata" (in a quiz) | treated as **"no"** | give a hint |
| "टाइपिंग वाला पाठ खोलो" / "pichla lesson" | not understood | open that lesson |
| "main thak gaya" | not understood | offer a break or a game |

Other gaps:
- Lessons are one-way. A "talk" step speaks, then unlocks **Next**. It never asks "समझ आया?",
  never listens, never checks.
- A question asked during a lesson is answered from the general answer bank. The answer
  ignores which step the child is on.
- A wrong answer in a quiz always gets the same hint. A second mistake should get a different,
  easier hint.
- The desktop helper (`agent/brain.py`) and the lessons window each have their own way of
  understanding commands (Python vs JavaScript). They drift apart.

### Navigation

- Voice can only do next / back / home / continue / games. The child cannot say a lesson's
  name, "level 3", "previous lesson" or "what should I do now?".
- "Help" opens a **text box**. That is useless for a child who cannot read or type yet.
- "Games" always jumps to Level 1.
- When nothing is understood there is no "you can say…" spoken suggestion on lesson screens.

### Words a beginner won't understand

The Hindi is mostly simple (average 13 words per line). But:
- **Words used before they are taught:** "राइट क्लिक", "विंडो", "ऐप", "आइकन", "टास्कबार" appear in
  early answers with no explanation.
- **Book words:** अभ्यास ×19, सुरक्षित ×11, संदेश ×7, विकल्प ×4, जानकारी ×4, पुष्टि ×3, काल्पनिक ×1.
  Spoken alternatives: प्रैक्टिस, सेफ़/बचा हुआ, मैसेज, चुनने वाली चीज़ें, बातें, पक्का करो, नकली.
- **Too many steps in one sentence:** "Notepad खोलो, टाइप करो…, Control और S दबाओ, My Work फ़ोल्डर
  खोलो, नाम लिखो, Save दबाओ" is six actions in one breath. One action at a time, then wait.
- **No everyday comparisons** for most terms. Good existing ones ("स्क्रीन टीवी जैसी होती है") prove
  the style works. It needs to be everywhere: folder = अलमारी का खाना, file = कॉपी का पन्ना,
  save = बस्ते में रखना, internet = सबके कंप्यूटर जोड़ने वाली सड़क.

### The AI part (why it "just reads")

- A model **is on disk** (`models/llm/qwen2.5-1.5b-instruct-q4_k_m.gguf`) but **is not running**:
  there is no `llama-server` executable and no `llama-cpp-python`. Every answer is therefore
  a fixed line from `faq.json`. That is safe, but it can't adapt.
- Qwen2.5-1.5B is **weak in Hindi**. Even when switched on it will produce stiff or wrong Hindi.
- The prompts (`pragya/llm.py`) are reasonable but miss what matters most for teaching:
  - They don't say who the child is: never used a laptop, may not read well.
  - They don't pass the lesson step the child is on.
  - There is no "explain again, simpler" mode and no "check understanding" question at the end.
  - There is no word list to stay inside, and no example of good output (few-shot).
  - The output is free text, not "facts from the answer bank, re-told".
- The "Pragati didi" persona and the name live in the prompts too.

---

## 2. Which models to use

The laptops are Windows, Core i3/i5, no GPU, **4 GB RAM** (worst case). Everything must work offline.

### Talking and explaining (language model)

Rule: **the small model re-tells facts we wrote; it never invents facts.** For a child, a wrong
"fact" is worse than "I don't know".

| Option | Size (Q4) | Licence | Hindi | Fit for 4 GB | Verdict |
|---|---|---|---|---|---|
| **Gemma 4 E2B-it** | ~2–3 GB | Apache-2.0 | Good multilingual by design (Google edge model) | Tight, OK with `ctx 1024` | **First choice to test** |
| Qwen3.5-2B / 4B-Instruct | 1.5 / 3 GB | Apache-2.0 | Better than Qwen2.5, still English-first | 2B fine, 4B only on 8 GB | Strong second |
| Qwen2.5-1.5B (on disk now) | 1 GB | Apache-2.0 | Weak, stiff | Fine | Keep as fallback only |
| Llama 3.2 3B | 2 GB | Llama licence | Officially supports Hindi | OK | Licence was ruled out in ARCHITECTURE.md |
| Sarvam-1 (2B) | 1.5 GB | Sarvam licence | Very good Hindi | OK | Base model, not a chat model; would need tuning |
| Gemma 4 E4B / Sarvam 30B | 5 GB+ | Apache-2.0 | Best | **No** (too big) | Use at **build time** only, see below |

None of these has a trusted Hindi score for *simple child-level explanation*. **Decide with the
bench kit** (`bench/llm_bench.py`) on the weakest laptop, using 30 real student questions in Hindi
and English, scored by a teacher for: correct, simple, short, kind.

**The bigger win is a "big model at build time" approach.** Use a large model (Sarvam-30B,
Gemma 4 E4B, or a cloud model) on our own computer to write **three versions of every
explanation**. A teacher reviews them and we ship them as content:
1. normal,
2. simpler ("समझ नहीं आया"),
3. with a daily-life example ("example do").

That covers most of what a child asks, works on any laptop, is checked by a human, and is
pre-recorded in the same voice. The small on-device model is then needed only for
questions outside the bank.

### Hearing (speech-to-text)

| Option | Notes | Verdict |
|---|---|---|
| **Vosk small hi + en-in** (installed) | 130 MB, fast, offline. Good for commands, weaker for free questions. Second pass added. | Keep for commands and the wake word |
| **AI4Bharat IndicConformer Hindi (ONNX int8)** | Built for Indian speech, about 12–14% word error on Indian benchmarks (self-reported). Hundreds of MB. | **Test as the free-question recogniser for Hindi** |
| Whisper small / IndicWhisper | Good, but slow on an i3 and heavy | Only if IndicConformer fails |

Also: **record 10 real students** (with consent, deleted after) and measure. Synthetic tests are
not enough for children's voices and classroom noise.

### Speaking (text-to-speech), Indian accent

| Option | Indian English | Hindi | Live on laptop | Verdict |
|---|---|---|---|---|
| Kokoro hf_alpha (now) | No (American/British) | Good | Yes | Keep for Hindi, after fixing V1 |
| **Write English words in Devanagari before speaking** (`Control` → `कंट्रोल`) | Indian-style English words inside Hindi | Good | Yes | **Do now.** Fixes V1 and the accent of English words in Hindi lessons |
| **Indic Parler-TTS** (AI4Bharat, ONNX export) | **Yes, natural Indian English** | Yes | Too slow live on an i3; fine at build time | **Use at build time** to pre-record every fixed line in Indian English (and maybe Hindi). Check licence/gating first. |
| Windows voices (Heera en-IN, Kalpana hi-IN) | Yes | Yes | Yes, built in | Live fallback for names and AI answers. Robotic, but Indian. |

One-voice rule stays: whatever we pick, recordings and live speech must be the **same voice**.
A practical pair for production: **Indic Parler-TTS for all recorded lines**, plus a live engine
tuned to sound close to it. Pick the live engine by listening test in the voice lab
(`ui/voice-lab.html`).

---

## 3. What to build, in order

### Now (1–3 days, no new downloads)
1. **Rename to Pragati** everywhere a child sees or hears it: UI text, answer bank, prompts,
   wake word; re-record affected clips. Keep the code folder name `pragya` for now (internal).
2. **Fix English words in Hindi speech (V1):** before speaking, turn the known English words in
   Hindi text into Devanagari (`tech_terms.json` already lists most of them), e.g. Enter →
   एंटर, Control → कंट्रोल. Re-record the 78 lines.
3. **"समझ नहीं आया" really works:** new commands `explain_simpler`, `example`, `dont_know`,
   `tired`, `open_lesson <name>`, `previous`. On a lesson step they say the step's *simpler* or
   *example* line; until the content exists, the AI or a short generic re-phrasing does it.
4. **Lessons become two-way:** after each talk step, Pragati asks "समझ आया?". She listens for
   5 seconds without a tap. "हाँ" moves on, "नहीं" gives the simpler line, silence shows Next.
   In quizzes she listens automatically after asking.
5. **Help = speak, not type:** "Help" says three things the child can say and starts listening.
   The text box is for teachers only.
6. **Plain-word pass** on all Hindi content: one action per sentence, replace book words, add a
   daily-life comparison to each new term, teach a word before using it.

### Next (1–2 weeks)
7. **Content v2:** for every lesson step and answer, add `simple` and `example` versions. Write them
   with a large model on our own computer, have a teacher check them, then pre-record them.
8. **Switch on the AI model** on Windows (`llama-server.exe` + the chosen GGUF), and benchmark Gemma 4
   E2B vs Qwen3.5-2B vs the current Qwen2.5-1.5B with the bench kit.
9. **New tutor prompt** (below): grounded in the current step + answer-bank facts, simple-word
   rules, a "check question" at the end, few-shot examples, and JSON output so we can check it.
10. **One command brain** for both windows (move command understanding to Python and share it).

### Later
11. IndicConformer for Hindi free questions; real-student listening test.
12. Indic Parler-TTS build-time recordings for Indian-English lines.
13. Teacher dashboard: show "questions Pragati could not answer", so the answer bank grows from
    real use.

---

## 4. Proposed tutor prompt (for step 9)

```
You are Pragati didi, a kind elder sister in a village school in India. The child in front of you
has NEVER used a computer and may not read well. Your job is to make one idea clear.

Child's level: {level_name}. They are on: "{lesson_title}", step: "{step_text}".
Facts you may use (do not add other facts): {facts_from_answer_bank}
Mode: {normal | simpler | example}

Rules:
- Speak {language}. If Hindi: everyday spoken Hindi, like talking to a younger sibling.
  Use तुम. Use words like दबाओ, खोलो, देखो. Never use: उपयोगकर्ता, आवश्यक, विकल्प, प्रक्रिया, सुरक्षित.
  Write English computer words in Devanagari (कीबोर्ड, माउस, फ़ोल्डर).
- At most 3 short sentences, one action per sentence.
- "simpler": shorter words, compare with something from home or school (copy, bag, almirah).
- "example": one everyday example the child has seen.
- If the facts do not answer the question, say you will ask the teacher. Never guess.
- End with ONE tiny check question the child can answer with हाँ/नहीं or one word.
Return JSON: {"say": "...", "check": "..."}
```

Few-shot pairs to put after it (written by a teacher):
- Q "फ़ोल्डर क्या होता है?" →
  `{"say":"फ़ोल्डर एक डिब्बे जैसा है। इसमें हम अपनी फ़ाइलें संभाल कर रखते हैं।","check":"क्या तुम्हारे बस्ते में भी अलग-अलग खाने हैं?"}`
- Mode simpler, step "Control और S दबाओ" →
  `{"say":"नीचे बाईं ओर कंट्रोल लिखा बटन दबा कर रखो। अब एस वाला बटन दबाओ। तुम्हारा काम बच गया।","check":"क्या ऊपर नाम बदल गया?"}`

---

## 5. Round 2 (9 Dec, afternoon): what the screenshots showed, and what changed

### Problems seen
1. **"कर्सर" explained as nonsense.** The word tour asked the model (Qwen2.5-1.5B) for every word, even
   ones we had already written. Its Hindi was broken ("प्राचीन संस्कृति के मुख्य हिंदुओं…") and was shown
   and spoken to the child. The click/double-click answer even had markdown (`**`, `1.`).
2. **"शुरू करो" heard as "शुर। ब्रों".** Free listening (Whisper-small) is weak on 1–3 word Hindi commands, and
   in the helper it guessed the language itself, giving English nonsense ("hai negara jola ka tv…").
3. **Live tasks didn't watch the screen.** Two tasks only; the child had to press "काम जाँचो"; no hints, no
   step-by-step help, no memory of what was done.
4. **Students who already know laptops** had to start with balloon-popping. The app asked "have you used a
   laptop before?" but never used the answer.

### What changed
| Area | Change |
|---|---|
| Word tour / "X क्या है" | Always the written line from `tech_terms.json` (15 words now, each with `simple` and `example`, so "समझ नहीं आया" and "example दो" work). The model may explain only an *unknown* word, only when `ai_teaching` is on, and only if `plain_reply()` passes: right language, no markdown or lists, a full last sentence. Same gate for speech feedback and writing tips. |
| Hearing commands | `STT.hear_commands()`: the recording is first matched against the command list only (Vosk grammar). If it is a command, that is the answer; if not (`[unk]` or low confidence), the normal free listening runs. Tested with Kokoro-spoken commands: **15/20 exactly right by command list, 0 false hits on free sentences**; Whisper alone got 9/20. Whisper now always uses the chosen language, a Hindi hint prompt, and rejects looping output ("। । । ।"). Both the lessons app and the desktop helper use it. |
| Live tasks → missions | 8 missions in `agent.json` (open Notepad, make "My Work", save a note, rename a file, move a file into a folder, Calculator, write about yourself, save a Paint drawing). Pragati watches the folder/windows every 1.5 s and ticks **by herself**; hints at 30 s and 60 s; then offers the step-by-step pointer guide. Voice: "सिखाओ" (show me), "हो गया" (check), "अगला टास्क", "रुको". Done missions are saved per student (`missions.json` in the data folder) and the next one is offered. New checks: `renamed`, `moved`. |
| Placement | After the first chat, a student who said "थोड़ा" or "हाँ, आता है" gets 8 quick hands-on checks (double-click, right-click, type a word, close button, Ctrl+S, Paint, address bar, password safety). Two misses on one = her lessons start at that level; earlier lessons are marked done (1 star, `placed`). Also by voice: "मुझे पहले से आता है". |

### Model test (Gemma 4 E2B vs Qwen2.5-1.5B)
See `docs/model_compare_2026-12-09.md`. Gemma gave clear, everyday Hindi on all 7 re-explanations; Qwen failed 3
and its other Hindi was broken. Recommendation: Gemma on 8 GB laptops, no AI on 4 GB ones, and
`ai_teaching` stays off until a teacher has read its replies. **Switched (9 Dec):** Gemma is in
`models/llm/` (checksum verified) and is chosen automatically on 8 GB laptops; `llm_model` in the config overrides.

### Keyboard practice (desktop helper)
Each key now says what it is for in plain words, with an everyday example, before asking the child to
press it, and gives one line to remember after (e.g. Enter: "ठीक है, आगे बढ़ो! नई लाइन या खोज शुरू करने के
लिए"). The practice grew from 7 to 13 keys: Delete, Caps Lock, arrows, Tab, Esc and Ctrl+Z were added.

### Questions we have no answer for
Before, any question with one familiar word got the nearest written answer ("स्क्रीन पर ब्लूटूथ का निशान क्या है?"
got the general screen answer). Now some ideas are marked weak in `faq.json` (`weak`: screen, laptop, name,
open, make, change…), and common grammar words are listed in `stop`. If the best answer rests only on weak ideas and
the question has a real word Pragati doesn't know (ब्लूटूथ, processor, warranty), she says she doesn't know yet.
Her close guess is offered first as a suggestion chip. The same rule is in `pragya/qa.py` and `ui/js/qa.js`; tests
check 122 questions, including 5 she must not answer, and that both matchers agree.

### Research: what to teach, in what order
Two well-used frameworks agree with the app's order and show what is missing:
- **PMGDISHA** (India's rural digital literacy scheme): 20 hours, 5 modules: introduction to digital devices,
  operating them, introduction to the internet, communication on the internet (email, messages), and using the
  internet for services, including digital payments (UPI, wallets) and citizen services (certificates).
- **DigComp 2.2** (EU): 5 areas: information and data literacy, communication and collaboration, digital
  content creation, **safety**, and problem solving.

Levels L0–L6 already cover devices, operating, internet basics and safety. **Gaps worth adding next** (each as
a lesson plus a mission):
1. *Problem solving:* "the screen froze / no sound / Wi-Fi is off": what to try before calling the teacher.
2. *Information literacy:* searching well, and "is this true?" (fake messages, forwarded rumours).
3. *Communication:* write and send an email with an attachment (L7 has the reply only).
4. *Digital payments, safe use only:* what UPI is, never share OTP/PIN. Teach by pictures and a pretend app; no
   real money or accounts.
5. *Content creation:* a simple document with a heading, and a 3-slide presentation.
6. *For students who already know laptops:* typing speed goals (words per minute), file organisation
   challenges, keyboard-only missions (Alt+Tab, Win+E, Ctrl+Z), and an "explain it to a friend" task. They
   learn more by teaching.

Sources: [PMGDISHA on myScheme](https://myscheme.gov.in/schemes/pmgdisha),
[PIB release on PMGDISHA](https://pib.gov.in/PressReleasePage.aspx?PRID=2037600),
[ICT Academy certification](https://www.ictacademy.in/DigitalIndia/),
[DigComp framework (EU JRC)](https://joint-research-centre.ec.europa.eu/digcomp/digcomp-framework_en),
[DigComp 2.2 report](https://publications.jrc.ec.europa.eu/repository/bitstream/JRC128415/JRC128415_01.pdf).

## Sources
- Gemma 4 E2B GGUF and Apache-2.0 licence: https://huggingface.co/ggml-org/gemma-4-E2B-it-GGUF
- Small model comparisons 2026: https://www.popularai.org/p/best-cpu-only-local-llm-2026 , https://tinyweights.dev/posts/best-small-language-models-2026/
- Sarvam-1: https://www.sarvam.ai/blogs/sarvam-1 ; Sarvam 30B/105B Apache-2.0: https://techcrunch.com/2026/02/18/indian-ai-lab-sarvams-new-models-are-a-major-bet-on-the-viability-of-open-source-ai/
- Indic Parler-TTS: https://huggingface.co/ai4bharat/indic-parler-tts ; ONNX export: https://huggingface.co/OpenVoiceOS/phoonnx-indic-parler
- IndicConformer Hindi ONNX: https://huggingface.co/OpenVoiceOS/ai4bharat-indicconformer-hi-onnx ; model card with WER: https://huggingface.co/Abhay-Verma031/indic-conformer-600m
- Independent ASR benchmark (results vary a lot by domain): https://arxiv.org/pdf/2602.03868

## 6. Round 3: pilot readiness (9 Dec)

| Problem | Change | Where |
|---|---|---|
| Speech vs noise judged by loudness only (Silero was listed but never used) | Silero VAD v5 decides when the child starts and stops talking; loudness stays as fallback | `pragya/vad.py`, `stt.py` |
| Wake word wakes on classroom chatter | Two checks like phone assistants: name-only list, then confidence ≥ 0.65, real speech (Silero), and a second full-vocabulary listen; rejections logged. Pilot config keeps it off | `stt.py`, `api.py`, `pragya.config.example.json` |
| Whisper-small may be slow on 4 GB laptops | Whisper size picked by RAM (`whisper-base` on 4 GB if installed) or `"whisper_model"` | `stt.find_whisper_model` |
| A crash leaves no trace; double start fights over the mic; log grows forever | Crash tracebacks in the log (all threads), one copy only, auto-restart (3 times in 10 min), log capped at ~6 MB | `pragya/guard.py`, `main.py` |
| No installer | Inno Setup installer from a USB folder: no admin, no internet, WebView2 check, start with Windows, optional signing | `tools/installer/pragati.iss`, `tools/build_windows.ps1 -Installer` |
| Never measured on a real laptop | `Pragati.exe --pilot-check`: hardware, models, mic, and timed listening/voice/AI on that CPU | `pragya/pilot_check.py` |

Still open: run the pilot check and a full lesson day on a real donated laptop; buy a code-signing
certificate; headsets with mics for students; log misheard commands during the pilot to tune the command list.
