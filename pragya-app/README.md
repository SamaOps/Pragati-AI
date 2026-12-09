# Pragati AI: pilot release (Windows, offline)

Pragati is a talking guide that teaches school children (class 5 and up) to use a laptop, starting from
zero. It runs fully offline on the donated 4 GB Windows laptops and speaks Hindi and English.

Pragati has two parts that work together:

- **The desktop helper**: a small talking face that stays on top of the Windows desktop, starts when the
  student logs in, and answers to **Ctrl+Space**, a tap, or its name. Like Siri or Jarvis, it does things on
  the real laptop ("notepad kholo", "awaaz badhao", "yeh kya hai?"). It also teaches them: "folder kaise
  banate hain?" starts a guided practice where Pragati points at the real buttons with a glowing ring,
  waits for the child to do each step, gives hints, and offers to do a step itself if the child is stuck.
  See [docs/DESKTOP_AGENT.md](docs/DESKTOP_AGENT.md).
- **The lessons window**: the learning map below, opened from the helper ("padhai shuru karo").

When the lessons window opens, Pragati greets the child, asks which language they want, learns their name, class and
picture by voice, teaches them how to talk to it, and then asks **"What do you want to do today?"**.
After that, the learning map takes them step by step:

| Step | What the child learns | How |
|---|---|---|
| 0 Meet your laptop | parts, power on/off, care | talking pictures, tap-the-part quiz |
| 1 Mouse and touchpad | click, double-click, drag, right-click, scroll | games (balloons, gifts, drag, scroll hunt) |
| 2 Keyboard | finding keys, Space/Enter/Backspace/Shift, typing their name, typing practice | on-screen keyboard game, typing tutor with accuracy and speed |
| 3 The Windows screen | Start menu, opening apps, minimise/maximise/close | practice desktop, then the **real** Notepad (checked automatically) |
| 4 Files and folders | new folder, move, delete, save a file | practice File Explorer, then a real folder and a real saved file |
| 5 Everyday tools | Paint, Calculator, volume and brightness | real Paint (checks the saved picture), calculator tasks, settings practice |
| 6 Internet, browser, apps | what the internet is, address bar, links, back, search, downloads, safe app installs, online safety | practice browser and practice app store (nothing goes online) |
| 7 Daily work skills | leave letter; job application form (A3); replying to an employer's email (A4); reading aloud (B1); introducing yourself (B2); mock job interview (B3) | letter checker; form that flags empty or invalid fields; offline practice inbox with a spam email to spot; read-along word highlighting; spoken feedback with 1–5 stars for fluency and grammar, grammar fixes, a better phrase and speaking pace |

**Real-task coaching:** for the lessons marked "real", Pragati shrinks into a small always-on-top helper
in the corner, opens the app for the child if asked, and checks by itself when the task is done (app
open or closed, folder or file created in the child's own folder `Documents\Pragati\<Name>-xxxx`).

## Talking to Pragati

The child taps the round blue face at the bottom (or presses **F2**) and speaks. Teachers can also turn
on a wake word ("Pragati") in the teacher screen. Things a child can say, in English or Hindi:

| Say | Hindi | What happens |
|---|---|---|
| "say again" | "dobara" | repeats the last sentence |
| "next" / "done" | "aage" | next step |
| "home" | "ghar" | home screen |
| "help me" | "madad" | says what the child can say, then listens |
| "I didn't understand" | "samajh nahi aaya", "phir se samjhao" | explains again: simpler words first, then an everyday example |
| "give an example" | "example do", "udaharan" | an everyday example (school bag, notebook page, TV…) |
| "I don't know" | "pata nahi" | in a quiz: an easier hint |
| "what do I do now?" | "ab kya karu" | repeats the current task, or starts the next lesson |
| "I am tired" | "thak gaya", "bore ho gaya" | offers a game or a rest |
| "previous lesson" | "pichla lesson" | the lesson before |
| "typing lesson" | "typing wala paath kholo" | opens a lesson by its name; "level 3" opens a level |
| "what can I ask?" | "kya puchu" | three questions to try |
| "slowly" | "dheere" | speaks slower |
| "stop" | "ruko" | stops talking |
| "my stars" | "mere star" | stars and badges |
| "start learning" | "seekhna hai" | continues where they left off |
| "game" | "khel" | mouse games |
| "open notepad" / "open paint" | "notepad kholo" | opens the app (whitelisted apps only) |
| "open my files" | "meri file kholo" | opens the child's folder |
| "Hindi" / "English" | "hindi mein" | changes language |
| "I already know this" | "mujhe pehle se aata hai" | a short skills check; she skips what the child knows |

On question screens the child can also say the answer ("the second one", "keyboard", "haan"). Any longer
sentence is treated as a question. "Notepad क्या है?" is a question (answered), "Notepad खोलो" is a command.
Children usually start with her name ("प्रगति दीदी, …"); the name is ignored. (प्रगति also means
"progress"; only "मेरी प्रगति" opens the stars page.)

**Lessons are a conversation.** After a lesson sentence Pragati listens for a few seconds without a tap,
and every couple of steps she asks "समझ आया?". "हाँ" goes on; "नहीं" gets the simpler version, then the
example, then a slow repeat with "ask your teacher". In quizzes the child can answer by voice, and a second
mistake (or "पता नहीं") gets an easier hint. Every lesson step and every answer has a teacher-checkable
`simple` and `example` version in `ui/content/curriculum.json` and `faq.json`, recorded in her voice.

**How she hears.** Short commands are first matched against the list of known commands only, so "शुरू करो"
cannot become "शुर ब्रों". Anything that isn't a command is heard as free speech (Whisper, in the language
the child chose; Vosk if Whisper is not installed). Add new command phrases in `ui/content/intents.json`.

**Students who have used a laptop before.** When a new student answers "थोड़ा" or "हाँ, आता है", Pragati
gives 8 quick hands-on checks (double-click, right-click, type a word, close button, Ctrl+S, Paint, address
bar, password safety). Her lessons start at the first one she can't do, and earlier lessons are marked done
(1 star). Any lesson can still be opened.

If no speech engine is installed, every screen still works by tapping, and the talk button opens a
type-or-tap box.

## Desktop helper: live tasks (missions)

"लाइव टास्क" in the helper gives real work on the real laptop, easiest first: open Notepad, make a "My Work"
folder, save a note, rename a file, move a file into a folder, Calculator, write about yourself, save a Paint
drawing (`missions` in `ui/content/agent.json`). Pragati **watches** the student's folder and windows and
ticks by herself when it is done. She gives hints after 30 and 60 seconds, then offers to show it step by step
with the pointer. The child can say "सिखाओ" (show me), "हो गया" (check), "अगला टास्क" or "रुको". Finished
missions are remembered per student, so the next one picks up where they left off.

The word tour ("कंप्यूटर शब्द", 15 words) always uses the lines written in `ui/content/tech_terms.json`.
"समझ नहीं आया" and "example दो" work on these too.

## Desktop helper: start options

| Command | What starts |
|---|---|
| `Pragati.exe` | desktop helper + lessons window |
| `Pragati.exe --agent` | desktop helper only (this is what runs at login) |
| `Pragati.exe --lessons-only` | lessons only, no desktop control |

Turn on "Start Pragati with Windows" in the teacher screen. Before the pilot, check each laptop model with:

```bash
python tools/agent_selftest.py --act
```

## Run it (developers)

```bash
cd pragya-app
python -m pip install -r requirements.txt
python -m pragya            # add --debug for dev tools
```

To try only the screens in any browser (no microphone, no real-app checks, data in the browser):

```bash
python3 -m http.server 8766 --bind 127.0.0.1 --directory ui
```

Pragati didi's Kokoro voice (models are from the kokoro-onnx GitHub release `model-files-v1.0`):

```bash
python -m pip install kokoro-onnx soundfile
curl -L -o models/tts/kokoro/kokoro-v1.0.int8.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx
curl -L -o models/tts/kokoro/voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

Tests:

```bash
python3 -m unittest discover -s tests
```

## Build for the laptops

On a Windows machine, from `pragya-app` (needs [Inno Setup 6](https://jrsoftware.org/isinfo.php) for `-Installer`):

```powershell
powershell -ExecutionPolicy Bypass -File tools\build_windows.ps1 -Installer
```

This runs the tests, builds `dist\Pragati\Pragati.exe`, and makes **`dist\usb\`**: `PragatiSetup.exe`, the
`models\` folder and `pragya.config.json`. Copy `dist\usb` to a USB stick and run `PragatiSetup.exe` on each
laptop. No internet and no admin password are needed. It installs into `%LOCALAPPDATA%\Programs\Pragati`,
starts Pragati with Windows, and checks for Edge WebView2. For laptops without WebView2, put Microsoft's
offline `MicrosoftEdgeWebView2RuntimeInstallerX64.exe` in `bin\` before building and the installer runs it.
Add `-Sign` to sign the app (set `PRAGATI_SIGN_PFX` and `PRAGATI_SIGN_PASSWORD`); unsigned, Windows says
"Unknown publisher" the first time. Without `-Installer` you get only the `dist\Pragati` folder to copy.

Data is saved in `%LOCALAPPDATA%\Pragya\` (`pragya.db`, `pragya.log`) and is kept on uninstall;
children's work is in `Documents\Pragati`.

**Before the pilot, on one real laptop of each model:** run `Pragati.exe --pilot-check` (add `--quick` to
skip the AI test). It checks RAM, disk, WebView2, every model, the microphone (say "प्रगति दीदी, शुरू करो"
when asked), and times listening, the voice and the AI on that CPU. The report opens in Notepad
(`pilot_check.txt` in the data folder); fix every FAIL line. If listening is too slow on 4 GB laptops, add
`models\stt\whisper-base`: those laptops pick it automatically.

**Keeping it running.** Only one Pragati runs at a time (a second start does nothing). If Pragati
crashes it restarts itself, at most 3 times in 10 minutes. Every crash is written to `pragya.log`, which
never grows past about 6 MB. The wake word is off unless `pragya.config.json` says
`"wake_word_allowed": true`, because a class of children talking wakes her by mistake: students tap the
orb or press Ctrl+Space.

**Releases and auto-update.** Push a tag such as `v0.1.2` and GitHub Actions (`.github/workflows/release.yml`)
builds `PragatiSetup.exe` on Windows with the tag as its version, and publishes it as a GitHub release
with a `.sha256` file. It then tests the update for real: it installs the previous release, runs
`Pragati.exe --update-now` and checks that the laptop ends up on the new version. When a laptop is online,
Pragati checks the latest release of `update_github_repo` 15 seconds after it starts. It refuses a file
whose SHA-256 doesn't match, and installs the update silently when Pragati is closed. The repo is private,
so each laptop's `pragya.config.json` needs `update_token`: a fine-grained token with read-only
"Contents" access to this one repo. Models and `pragya.config.json` are not in the release and are
kept as they are. `Pragati.exe --update-now` installs the latest release straight away.

## Models and engines (not included: download them once, with permission)

Nothing below is downloaded automatically. Each piece is optional, and Pragati works without it:

```
pragya-app/
  models/
    stt/vosk-model-small-hi-0.22/        Hindi speech recognition (~42 MB)
    stt/vosk-model-small-en-in-0.4/      Indian English speech recognition (~36 MB)
    stt/whisper-small/                   free speech (faster-whisper int8, ~480 MB); whisper-base for slow 4 GB laptops
    stt/silero_vad.onnx                  Silero VAD v5 (~2 MB, MIT): tells speech from classroom noise
    tts/kokoro/kokoro-v1.0.int8.onnx     Kokoro-82M live voice, Pragati didi (optional, 92 MB; the full kokoro-v1.0.onnx, ~310 MB, also works)
    tts/kokoro/voices-v1.0.bin           its voices (Hindi: hf_alpha, hf_beta); also `pip install kokoro-onnx`
    tts/hi/<voice>.onnx (+ .onnx.json)   Piper Hindi voice (optional)
    tts/en/<voice>.onnx (+ .onnx.json)   Piper English voice (optional)
    llm/gemma-4-E2B-it-Q4_0.gguf         AI tutor, used on laptops with 8 GB RAM (~2.8 GB, optional)
    llm/qwen2.5-1.5b-instruct-q4_k_m.gguf  smaller AI, used on 4 GB laptops (~1 GB, optional)
  bin/
    llama/llama-server.exe               from a 2026 llama.cpp Windows CPU release (older ones cannot read Gemma 4)
    piper/piper.exe                      only if using Piper voices
  pragya.config.json                     optional (see pragya.config.example.json)
```

**Which AI model runs.** Pragati picks Gemma 4 E2B when the laptop has 8 GB of RAM or more, and the small
Qwen model on 4 GB laptops (it is faster there, but its Hindi is weak; see
`docs/model_compare_2026-12-09.md`). To force one, set `"llm_model": "gemma-4-E2B-it-Q4_0.gguf"` in
`pragya.config.json`. Either way, the model only talks to children after a teacher turns on
`"ai_teaching": true`. Until then the written answers do all the teaching.

| Missing piece | What happens |
|---|---|
| Vosk models | tap and type instead of voice input |
| Kokoro / Piper / custom voice | recorded sentences still play; the rest uses Windows voices (install the Hindi and English (India) speech packs: Settings > Time & language > Speech) |
| LLM or llama-server | questions are answered from the offline FAQ only |

**The AI model only speaks to children after you allow it**: set `"ai_teaching": true` in
`pragya.config.json` once the model has passed the benchmark (`bench/`) with a teacher checking its Hindi.
Until then it is used only to understand commands, never to say anything. (Tested 9 Dec: Qwen2.5-1.5B
writes broken Hindi, so it stays off. Candidates: Gemma 4 E2B, Qwen3.5-2B; see docs/IMPROVEMENT_PLAN.md.)
When allowed, it answers only questions the answer bank does not cover, only from our own facts, and
re-explains when no `simple`/`example` line exists. Checked answers are always used as written.

The AI model starts in the background after the window opens, so lessons, voice and commands are ready
straight away even on a slow 4 GB laptop (this avoids the one-minute Ollama warm-up the team saw).

## Pragati didi's voice: one voice, everywhere

Pragati speaks with **one** voice: **Kokoro-82M**, Hindi female voice `hf_alpha` (settings in
`ui/content/voice.json`). It speaks Hindi, and English with an Indian accent.

- Fixed sentences (about 2,300 per language, including the simpler and example versions) are recorded
  once with Kokoro and shipped as small Ogg Opus files (`ui/audio`), so they play instantly.
- **English words inside Hindi sentences** ("Control", "Enter", "Notepad") are respelled in Devanagari for
  the voice only (`ui/content/pronounce.json`: Control → कंट्रोल), so she says them like an Indian teacher
  and the sentence is spoken as one piece. The screen still shows the English word. If a word sounds
  wrong, add it there and run `python tools/prerender_audio.py --engine kokoro --redo-mixed`. Sentences with a name or a score are made live by
  Kokoro on the laptop. Recordings are used only when they were made with the same voice that speaks live
  (`manifest.json` "voice"), so two voices are never mixed.
- Only one window talks at a time: when the lessons window starts talking, the floating helper stops, and
  the other way round. When the lessons window is open, the floating helper does not greet.
- If Kokoro is missing on a laptop, every message uses one Windows voice instead (Swara or Kalpana for Hindi,
  Neerja or Heera for English), never a mix.

```bash
python tools/prerender_audio.py --engine kokoro --prune   # record new sentences, delete unused ones (only new lines are recorded)
python tools/voice_lab.py                                 # compare voices side by side in ui/voice-lab.html
python tools/dev_server.py                                # browser preview with the real voice and answers (http://127.0.0.1:8766)
```

While she talks, the caption lights up word by word, so children can read along.
See `docs/VOICE_AND_SPEECH.md` for the models, licences and what to check before the pilot.

## Answering students' questions

`ui/content/faq.json` holds about 100 checked answers in Hindi and English (laptop, mouse, keyboard,
Windows, files, apps, internet safety, email, forms, interviews, and small talk). Questions are matched by
ideas, not exact words, so "folder kaise banate hain", "फ़ोल्डर कैसे बनाते हैं" and "how do I make a new
folder" all find the same answer (`ui/js/qa.js` and `pragya/qa.py`, same rules; `tests/qa_cases.json` has
111 student-style questions that must pass).

Every answer is a small conversation: buttons for **Show me** (the lesson that teaches it), **Show me on my
laptop** (the desktop helper walks through it), **Did you mean…?** for close questions, and **Ask another**.
After a spoken answer Pragati listens once more for a follow-up. Questions outside laptops get a polite
reply with topics to try. With the optional AI model installed, unknown laptop questions are answered by
Qwen 2.5 using Pragati's own answers as facts, and every reply passes the safety check.

## What children see

- **Pragati didi's face** in the dock and in the floating helper: her eyes follow the mouse, she blinks,
  nods while talking, tilts her head while listening, smiles after a right answer and looks "oops" after
  a wrong one (`ui/js/mascot.js`, `ui/css/mascot.css`).
- **Home**: a greeting for the time of day, a daily goal ring (2 lessons), and a winding journey map with
  the child's avatar on the level they are on. Stars and the days-in-a-row streak sit in the top bar.
- **Lessons**: a progress track with the child's avatar running to the flag, squishy buttons, answers
  that pop in, "🔥 3 in a row!" for right answers in a row, stars that fly to the counter, and a badge
  when a whole level is done.
- All motion is short and stops when Windows "Show animations" is off (reduced motion).

## Teacher screen

On the "Who is learning today?" screen, tap **Teacher**. The first PIN is `123456`, and it must be changed
at the first login. The screen shows each student's lessons, stars and last activity; flags students who
are stuck (3 or more tries) or inactive for 7 days; shows each child's history; and has the school name,
the wake-word switch, and **Export progress (CSV)** for the pilot report.

## Code map

| Path | What it is |
|---|---|
| `pragya/main.py` | starts the desktop helper and the lessons window (pywebview + Edge WebView2) |
| `pragya/agent/` | desktop helper: brain (commands and guides), Windows layer, pointer overlay, hotkey |
| `ui/orb.html`, `ui/js/orb.js` | the floating helper's screen |
| `ui/content/agent.json` | apps, app explanations and real-screen guides (edit to add guides) |
| `pragya/api.py` | everything the screens can ask the laptop to do |
| `pragya/stt.py` | offline speech recognition (Vosk), push-to-talk and wake word |
| `pragya/tts.py` | live voice (custom command, Kokoro or Piper) |
| `ui/content/voice.json` | Pragati didi's voice: Kokoro voice and speed, Windows fallback voices |
| `ui/js/voice.js`, `ui/js/mascot.js` | speaking (one voice) with word-by-word captions; Pragati's face (shared by both windows) |
| `ui/content/faq.json`, `ui/js/qa.js`, `pragya/qa.py` | answers to students' questions and how questions are matched |
| `tools/dev_server.py` | browser preview with the real back end (voice, answers, database) |
| `tools/voice_lab.py`, `ui/voice-lab.html` | compare voices side by side |
| `pragya/llm.py` | AI helper: FAQ first, then Qwen 2.5 1.5B via llama-server, with safety checks |
| `pragya/actions.py` | opening whitelisted apps and checking real tasks |
| `pragya/store.py` | SQLite: students, progress, attempts, teacher PIN, CSV export |
| `ui/content/*.json` | the curriculum, voice commands, FAQ and safety words (edit these to change lessons) |
| `ui/js/` | screens, lesson player, games, practice simulators |

Note: the earlier architecture plan used Tauri. The pilot uses Python + pywebview instead, because the
speech, AI and Windows checks are Python libraries and the team can change it without a Rust toolchain.
