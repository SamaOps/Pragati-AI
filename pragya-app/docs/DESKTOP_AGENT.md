# Pragati desktop agent: design

Pragati is not only an app window. It lives on the Windows desktop like Siri or Jarvis: a small talking
helper that is always on top, starts when the student logs in, answers to **Ctrl+Space** (or its name,
or a tap), works on the **real** laptop, and teaches while it works. Everything is offline.

## What the student experiences

1. **Laptop starts → Pragati appears** in the bottom-right corner, above the taskbar, and greets them.
   The first time, it offers: "Shall I show you around your laptop screen?"
2. **The desktop tour** runs on the real screen. A glowing ring and arrow point at the real
   desktop, taskbar, Start button (it waits until the child clicks it), clock and sound, and Recycle Bin.
3. From then on, the child presses **Ctrl+Space** (or taps the face) and says what they want, in Hindi,
   Hinglish or English:

| The child says | Pragati does |
|---|---|
| "notepad kholo" / "open paint" | opens it, and teaches the shortcut: "Next time: Windows key, type notepad, Enter" |
| "notepad kaise kholte hain?" | **guided practice**: points at Start, waits for the click, "now type notepad", waits, "press Enter", checks Notepad opened |
| "folder kaise banate hain?" | opens the child's own folder and guides right-click → New → Folder → name it, checking each step |
| "file save karna sikhao" | opens Notepad: type a line → Ctrl+S → name it → checks the title shows the saved name |
| "copy paste sikhao", "window kaise badlein", "minimize kaise karte hain", "screenshot", "laptop band kaise karte hain" | guided practice on the real screen |
| "paint dhundo" / "search for calculator" | guided search: Start → type → Enter |
| "yeh kya hai?" / "what is this?" | looks at the front window and explains it ("This is Notepad. To save, press Control and S.") |
| "isko band karo", "chhota karo", "bada karo" | closes, minimises or maximises the window the child was using |
| "awaaz badhao", "mute", "roshni kam karo" | volume and brightness |
| "kitne baje hain", "aaj kya tareekh hai", "battery kitni hai" | answers from the laptop |
| "padhai shuru karo" / "lessons" | opens the lessons window (the learning map) |
| any other question | offline FAQ first, then the small model, safety-checked, no actions |

During guided practice the child can say **"phir se"** (repeat), **"ho gaya"** (done), **"tum karo"**
(do this step for me), **"peeche"** (back) or **"ruko"** (stop). If they are stuck for about 40 seconds,
Pragati offers to do the step itself, so the child sees how it is done, and then moves on.

## How it works

```
 Ctrl+Space / "Pragati" / tap
          │
   ┌──────▼──────┐   speech (Vosk, offline)   ┌──────────────────────────┐
   │  Orb window │ ─────────────────────────▶ │ Agent brain (rules)      │
   │  (always on │ ◀── say / show ─────────── │  command? → OS action     │
   │   top)      │                            │  "how do I"? → guide      │
   └─────────────┘                            │  question? → FAQ → model  │
                                              └────────────┬─────────────┘
          ┌─────────────────────┬───────────────────────────┼──────────────────────┐
   ┌──────▼──────┐     ┌────────▼────────┐        ┌─────────▼─────────┐   ┌────────▼────────┐
   │ Pointer     │     │ Windows layer   │        │ Guide runner      │   │ Lessons window  │
   │ (glow ring  │     │ keys, windows,  │        │ speak → point →   │   │ (learning map,  │
   │  + arrow,   │     │ apps, clipboard,│        │ watch → hint →    │   │  games, A1–A3,  │
   │  click-     │     │ battery, Start  │        │ offer "tum karo"  │   │  B1–B2, teacher)│
   │  through)   │     │ menu, UIA       │        └───────────────────┘   └─────────────────┘
   └─────────────┘     └─────────────────┘
```

| Part | File | Notes |
|---|---|---|
| Orb window | `ui/orb.html`, `ui/js/orb.js`, `ui/css/orb.css` | frameless, always on top, draggable; grows to show a guide card |
| Brain | `pragya/agent/brain.py` | Hindi/Hinglish/English rules; **the AI model never chooses actions** |
| Guides | `ui/content/agent.json` | 11 real-screen guides plus app tips, editable without code |
| Windows layer | `pragya/agent/winos.py` | ctypes only (plus optional `uiautomation` to find Start/search on Windows 10 and 11) |
| Pointer | `pragya/agent/overlay.py` | Tkinter, transparent, click-through, never takes focus |
| Glue | `pragya/agent/service.py`, `pragya/main.py` | hotkey thread, wake word, links the orb with the lessons window |

**How Pragati "sees" progress** without screenshots or AI vision (fast on a 4 GB laptop):

| Check | How |
|---|---|
| Start menu open or closed | front window belongs to StartMenuExperienceHost / SearchHost |
| App opened | window found by process name or title |
| Typed something | Notepad's title gets a `*` |
| Saved | title no longer says "Untitled" |
| Save box open | front window is a Windows dialog (`#32770`) or says "Save" |
| Copied | the Windows clipboard sequence number changed |
| Screenshot | clipboard now has an image |
| Folder made or renamed | the child's folder listing changed |
| Minimised, maximised or closed | window state |
| Things Pragati cannot see (a right-click) | the child says "ho gaya" or taps Done |

## Safety (BRD 1.8 and 2.8: minors, no open chat)

- Actions come only from fixed rules in `brain.py`. A question goes to the FAQ or the model, which can
  only *answer*, so nothing a child (or a web page) says can make the model press keys.
- Apps: a whitelist only (Notepad, Paint, Calculator, File Explorer, Edge, Settings, Camera, and Word, Excel
  and PowerPoint if installed). No command prompt, no shell commands built from speech.
- Files: Pragati only creates or renames folders inside the child's own folder (`Documents\Pragati\<Name>-xxxx`). It never
  deletes anything. "Close" sends a normal close, so the app still asks "Save?".
- The safety word lists are checked before anything else, on every sentence.
- Pragati never acts on its own windows, and keys go to the window the child was using.
- Everything is offline. The browser guide tells children there is no internet and does not open websites.

## Starting with Windows

Teacher screen → "Start Pragati with Windows" (current user, no admin, `HKCU\...\Run`, runs `Pragya.exe --agent`).

| Command | What starts |
|---|---|
| `Pragya.exe` | helper + lessons window |
| `Pragya.exe --agent` | helper only (used at login) |
| `Pragya.exe --lessons-only` | lessons only (no desktop control, e.g. for an exam lab) |

The hotkey can be changed in `pragya.config.json`: `"hotkey": "ctrl+space"`.

## Check it on a real laptop

```
python tools\agent_selftest.py          reads only
python tools\agent_selftest.py --act    opens Notepad, presses keys, shows the pointer
```

It prints PASS, WARN or FAIL for: finding the Start button, search, tray and Recycle Bin on the screen; the pointer;
Start menu detection; opening and finding Notepad; Hindi typing; copy detection; minimise, maximise and restore.

## What is tested and what is not

| | Status |
|---|---|
| Brain: commands in 3 languages, guides, hints, "do it for me", safety, folders | 16 automated tests with a fake Windows (`tests/test_agent.py`) |
| Orb UI states (idle, offer, guide card) | checked in the browser (demo mode) |
| Orb + lessons + brain wiring in Python | smoke-tested with a fake window |
| **Real Windows behaviour** (pointer position, Start detection on Windows 10 vs 11, focus, hotkey, autostart) | **not yet run: needs `agent_selftest.py --act` on a Sama laptop** |

## Mapping to the BRD/FSD

| PDF item | Where |
|---|---|
| F1 profiles (name, class, language), several students per laptop | lessons onboarding; the agent knows who is logged in |
| F2 A1 typing (accuracy, WPM) | lesson `l2_typing` |
| F2 A2 files and folders (app checks the file exists) | lessons `l4_real_*` + agent guides `make_folder`, `save_file` |
| F2 **A3 job form** (flags empty or invalid fields) | lesson `l7_form` (practice person "Asha", so no real personal data) |
| F2 "Repeat" / "Explain in Hindi" / Help by voice | every screen + the orb |
| F2 **A4 email** to a mock employer (subject, greeting, body, sign-off) | lesson `l7_email`: offline practice inbox (with a spam email to spot), rule checks decide pass; the small model, if installed, adds one safety-checked tip |
| F3 B1 read aloud (missed words) | lesson `l7_read` |
| F3 B2 introduce yourself: grammar fixes, one better phrase, pace, 1–5 stars for fluency and grammar | lesson `l7_intro` (pace from speech timing when the speech engine is installed) |
| F3 **B3 mock interview**: 3 fixed questions, feedback each, overall tip | lesson `l7_interview` |
| F4 progress: stars, streak, first vs latest B2 score | "My stars and badges" screen |
| F5–F7 teacher PIN, progress, flags, CSV | teacher screen |
| 2.8 offline, safety, Hindi and English | as above |
| Not built yet | the optional 4-digit student PIN (F1) |
