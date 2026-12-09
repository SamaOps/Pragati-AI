# Pragati AI — What We Have Built (Simple Overview)

**Pragati AI** is an offline computer teacher for students who have never used a laptop before. It works in **simple Hindi and English** without needing internet.

---

## 1. What Students Learn
31 step-by-step lessons across 8 levels, plus live practice:
- **Laptop Basics:** Parts of a laptop, turning it on/off safely, taking care of it.
- **Mouse & Touchpad:** Fun balloon/gift games to learn click, double-click, drag, right-click, and scroll.
- **Keyboard:** Finding letters, Space, Enter, Backspace, Shift, typing their name, and typing practice.
- **Windows Screen:** Desktop, Start menu, taskbar, opening/closing windows on the real laptop.
- **Files & Folders:** Creating folders and writing/saving files.
- **Everyday Tools:** Using Paint, Calculator, sound, and brightness.
- **Internet & Safety:** What a browser/website is, downloading safely, avoiding fake links/scams.
- **Job & Work Skills:** Writing a leave letter, filling a job form, replying to emails, reading English aloud, and mock job interviews.
- **Bonus Modes:** **Tech Words** (simple meanings with daily-life examples) and **Live Tasks** (Pragati guides the child on the real Windows screen).

---

## 2. Student Mode
- **Floating Desktop Helper (Jarvis-style):** A friendly helper on the desktop that introduces itself and guides students on real Windows tasks.
- **Lessons & Games Window:** Interactive lessons that check *"समझ आया?"* (Did you understand?), give simpler explanations or everyday examples if the child is stuck, and give hints on quizzes.

---

## 3. Voice Chat
- Students can **talk to Pragati by voice** in Hindi or English (tap the mic button or press `Ctrl + Space`).
- Pragati listens offline and replies in a **friendly Indian Hindi & English voice** (works completely without internet).

---

## 4. Normal Chat (Typing)
- Students can also **type questions** or tap quick buttons.
- Pragati answers from a checked teacher-written answer bank first, and uses an offline AI tutor for new questions (with child-safety checks so nothing unsafe is shown).

---

## 5. Multiple Profiles
- Many students can share **one school laptop**.
- Each student has their own profile (Name, Class, Hindi/English choice, Avatar, and Computer Experience).
- Every student's stars, completed lessons, and chat history stay separate.

---

## 6. Teacher Mode (Basic Pilot Version)
- Protected by a **Teacher PIN** (default `123456`).
- Teachers can:
  - See all students' progress and who is **stuck** on a lesson.
  - Export student progress to **CSV (Excel)**.
  - Review and approve (`✓`) or remove (`✗`) new answers given by the AI.
  - Trigger **Sync Now** or **Check for Updates**.
- *(Note: This is a simple on-laptop teacher view right now — a full multi-school web dashboard can be added later.)*

---

## 7. Usage Data in Backend
- Everything works **offline** on the laptop.
- Whenever the laptop connects to Wi-Fi, it automatically sends **anonymous usage data** (how many students used it, time spent, lessons passed, where students got confused, and app version) to our cloud database (**Render + Supabase**).
- **Privacy-safe:** Student names and voice recordings are **never** sent to the cloud.
