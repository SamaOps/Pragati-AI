# Sama Didi (earlier: AI Didi, Computer Didi) Desktop Agent: Design

Computer Didi is not only an app window. She lives on the Windows desktop as a friendly talking helper that stays on top, starts when the student logs in, responds to **Ctrl+Space** (or her name, or a tap), works on the **real** laptop, and teaches while she works. Everything runs 100% offline.

## What the Student Experiences

1. **Laptop starts → Computer Didi appears** in the bottom-right corner, above the taskbar, and greets the student.
   The first time, she offers to guide them around the laptop screen.
2. **The desktop tour** runs on the real screen. A glowing ring and arrow point at the real desktop, taskbar, Start button (waiting until the student clicks it), clock and sound, and Recycle Bin.
3. From then on, the student presses **Ctrl+Space** (or taps Didi) and speaks or types in Hindi, Hinglish, or English:

| The student says | Computer Didi does |
|---|---|
| "notepad kholo" / "open paint" | Opens it, and teaches the shortcut: *"Next time: Windows key, type notepad, Enter"* |
| "notepad kaise kholte hain?" | **Guided practice**: points at Start, waits for click, *"now type notepad"*, waits, *"press Enter"*, verifies Notepad opened |
| "folder kaise banate hain?" | Opens the student's folder and guides right-click → New → Folder → name it, checking each step |
| "file save karna sikhao" | Opens Notepad: type a line → Ctrl+S → name it → verifies title shows the saved name |
| "copy paste sikhao", "window kaise badlein", "minimize kaise karte hain", "screenshot", "laptop band kaise karte hain" | Guided practice on the real screen |
| "paint dhundo" / "search for calculator" | Guided search: Start → type → Enter |
| "yeh kya hai?" / "what is this?" | Checks the active window and explains it (*"This is Notepad. To save, press Control and S."*) |
| "isko band karo", "chhota karo", "bada karo" | Closes, minimizes, or maximizes the active window |
| "awaaz badhao", "mute", "roshni kam karo" | Adjusts volume and brightness |
| "kitne baje hain", "aaj kya tareekh hai", "battery kitni hai" | Answers from the laptop |
| "padhai shuru karo" / "lessons" | Opens the lessons & syllabus window |
| any other question | 7-stage offline pipeline (checked answers → Class 5–12 syllabus → approved Q&A → local LLM), safety-checked |

During guided practice the student can say **"phir se"** (repeat), **"ho gaya"** (done), **"tum karo"** (do this step for me), **"peeche"** (back), or **"ruko"** (stop). If stuck, Didi offers step-by-step hints before demonstrating.

## How It Works

```
 Ctrl+Space / "Didi" / tap
          │
   ┌──────▼──────┐   STT (Silero VAD + Whisper + Vosk)   ┌──────────────────────────┐
   │  Orb window │ ────────────────────────────────────▶ │ Agent brain (rules)      │
   │  (always on │ ◀── say / show ────────────────────── │  command? → OS action    │
   │   top)      │                                       │  "how do I"? → guide     │
   └─────────────┘                                       │  question? → 7-stage QA  │
                                                         └────────────┬─────────────┘
          ┌─────────────────────┬───────────────────────────┼──────────────────────┐
   ┌──────▼──────┐     ┌────────▼────────┐        ┌─────────▼─────────┐   ┌────────▼────────┐
   │ Pointer     │     │ Windows layer   │        │ Guide runner      │   │ Lessons window  │
   │ (glow ring  │     │ keys, windows,  │        │ speak → point →   │   │ (84 lessons,    │
   │  + arrow,   │     │ apps, clipboard,│        │ watch → hint →    │   │  61 syllabus    │
   │  click-     │     │ battery, Start  │        │ offer "tum karo"  │   │  units, teacher)│
   │  through)   │     │ menu, UIA       │        └───────────────────┘   └─────────────────┘
   └─────────────┘     └─────────────────┘
```

| Part | File | Notes |
|---|---|---|
| Orb window | `ui/orb.html`, `ui/js/orb.js`, `ui/css/orb.css` | Frameless, always on top, draggable; expands to show cards & replies |
| Brain | `pragya/agent/brain.py` | Hindi/Hinglish/English rules; **the AI model never chooses OS actions** |
| Guides | `ui/content/agent.json` | Real-screen guides plus app tips, editable without code |
| Windows layer | `pragya/agent/winos.py` | `ctypes` + `uiautomation` to locate Start/search and monitor windows |
| Pointer | `pragya/agent/overlay.py` | Tkinter transparent click-through highlight ring, never steals focus |
| Glue | `pragya/agent/service.py`, `pragya/main.py` | Hotkey thread, wake word, connects orb with the lessons window |

**How Didi "sees" progress** without screenshots or AI vision (fast on 4 GB laptops):

| Check | How |
|---|---|
| Start menu open or closed | Active window belongs to `StartMenuExperienceHost` / `SearchHost` |
| App opened | Window found by process name or title |
| Typed something | Notepad's title gets a `*` |
| Saved | Title no longer says `"Untitled"` |
| Save box open | Active window is a Windows dialog (`#32770`) or says `"Save"` |
| Copied | Windows clipboard sequence number changed |
| Screenshot | Clipboard now holds an image |
| Folder made or renamed | Student's folder listing changed |
| Minimized, maximized, or closed | Window state |
| Actions not directly visible (e.g. right-click) | Student says `"ho gaya"` or taps Done |

## Safety (Minors, Guardrailed Desktop Control)

- Actions come only from deterministic rules in `brain.py`. Open questions go to the answer pipeline, which can only *reply* — nothing a student says can make the LLM press keys.
- Apps: strict whitelist only (Notepad, Paint, Calculator, File Explorer, Edge, Settings, Camera, and Office apps if installed). No shell or command prompt execution from speech.
- Files: Didi only creates or renames folders inside the student's own folder (`Documents\Pragati\<Name>-xxxx`). Never deletes files.
- Safety word lists (`safety.py` / `safety.json`) run on every input and output.
- Didi never acts on her own windows, and keystrokes go only to the target window.

## Starting with Windows

Configured via installer (`tools/installer/pragati.iss`) or Teacher screen (`HKCU\...\Run`, no admin required):

| Command | What starts |
|---|---|
| `Pragati.exe` | Floating Computer Didi companion |
| `Pragati.exe --with-lessons` | Companion + lessons window |
| `Pragati.exe --lessons-only` | Lessons window only (no desktop control) |
| `Pragati.exe --update-now` | Silent update check & install, then exit |
