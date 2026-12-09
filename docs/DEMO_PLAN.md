# Pragya AI: Concept and Demo Plan

8 Dec 2026 · For the team, while we wait for the primary concept
Related: [Architecture](../ARCHITECTURE.md) · [Model selection and voice design](MODEL_SELECTION_AND_VOICE_DESIGN.md) · [Benchmark kit](../bench/README.md)

---

## 1. The concept in one paragraph

**Pragya is a friendly voice teacher that lives inside a donated Sama laptop.** A student who has never used a computer taps their name, and Pragya talks them through real tasks, one small step at a time: typing a sentence, filling a job form, reading English aloud and introducing themselves for an interview. Pragya speaks Hindi or English. Every instruction is spoken **and** written, and it checks the student's work and cheers them on. It never needs the internet. The teacher sees who is practising and who is stuck, and can export the numbers on a USB stick.

## 2. Design principles for first-time computer users

These are built into the prototype. Keep them in the real app.

| Principle | What it looks like |
|---|---|
| **Pragya always talks first** | Every screen speaks its instruction on arrival and shows it as a caption at the bottom |
| **One thing per screen** | Big cards, one task, one main green or blue button |
| **Pictures + words** | Every card has a big icon (💻 🗣️ ⭐) so students who read slowly still find their way |
| **Huge targets** | Buttons at least 60 px tall; text 20 px+; works with the touchpad or a mouse |
| **Same help bar everywhere** | Bottom bar: 🎤 Pragya · 🔁 Repeat · अ/A Hindi/English · ❓ Help · 🏠 Home. Never moves |
| **Language switch in one tap** | Top-right हिंदी / English toggle; Pragya repeats the last sentence in the new language |
| **Mistakes are safe** | Red box + a spoken, kind hint ("Almost! Look at the red box…"). Never "Error" |
| **Show progress** | Step bars inside lessons; stars and a streak; "first try vs latest" for speaking |
| **Offline is visible** | Green "📴 Offline" pill so teachers and the panel can see it works without internet |
| **Minimal data** | Name and class only. No phone, no photo, no email. Said on screen when creating a profile |

## 3. Clickable prototype (ready now)

Run `.venv/bin/python -m pragya` (or `tools/dev_server.py`) on any laptop. It works offline with no internet required.

What works today:
- **Waking-up screen** that hides model loading time (the Ollama warm-up problem)
- **Profiles:** name tiles, "I am new", class picker, language choice
- **A1 Typing basics:** live green/red letters, accuracy %, words per minute, stars
- **A3 Job form:** Pragya guides box by box, the phone/email/required checks, spoken hint for the first red box
- **B1 Read aloud:** shows exactly which words were skipped (green/red)
- **B2 Introduce yourself:** fluency and grammar stars, "Instead of *X*, say *Y*", one better phrase
- **My progress:** lessons, stars, streak, first vs latest B2
- **Teacher mode:** PIN pad (prototype PIN `123456`), class table with ⚑ flags for "stuck" and "inactive 7+ days", attempt history, **Export CSV**, and a button that adds 5 demo students for filming
- **Command bar (Siri-style, offline):** type or tap "dobara bolo", "aage", "hindi mein batao", "help". Commands work in English, Hindi and Hinglish without any AI
- **Help:** lesson-scoped answers; off-topic questions get a polite refusal

What is simulated in the prototype (and real in the app):
- **Listening:** the red button runs a timer; the student types what they said or taps "Use demo answer". The real app uses offline speech-to-text.
- **B2 feedback** uses grammar rules. The real app asks the local LLM and keeps these rules as the fallback.
- **Voice:** uses the voices installed on the laptop. On Windows, install the **Hindi** and **English (India)** speech packs (Settings → Time & language → Speech) to get Kalpana/Heera. Without them, Pragya still shows every sentence as a caption.

## 4. Demo plan

### 4.1 Live demo for the panel or a school (5 minutes)

| Time | Show | Say |
|---|---|---|
| 0:00 | Laptop with Wi-Fi **off** (show the taskbar icon), open Pragya | "This is a ₹10,000 refurbished laptop. There is no internet." |
| 0:20 | Waking-up screen → "Who is learning today?" spoken aloud | "Pragya talks first, so a student who has never used a computer knows what to do." |
| 0:40 | Create profile "Pooja, class 11, हिंदी" | "Only a name and class. Nothing else leaves this laptop." |
| 1:10 | **A3 job form** in Hindi: type a 5-digit phone number, press Submit, hear the hint, fix it | "It checks the real task and explains the mistake in her language." |
| 2:10 | Switch to English, **B1 read aloud** with one word skipped → red word | "It catches the exact word she missed." |
| 2:50 | **B2 "Tell me about yourself"** → stars + "Instead of 'Myself Pooja', say 'My name is Pooja'" | "Short, kind, specific feedback, in under 10 seconds, on this laptop." |
| 3:40 | Ask Help an off-topic question ("cricket score?") → polite refusal | "It only talks about the lesson. That matters with minors." |
| 4:10 | Teacher mode → flags → **Export CSV** to a USB stick | "The teacher sees who is stuck. Sama gets pilot numbers without any server." |

**Backup plan:** keep a second laptop already on the profile screen, and a screen recording of the full flow on a USB stick.

### 4.2 30-second video (from the FSD, mapped to prototype screens)

| Time | Screen | Voice-over |
|---|---|---|
| 0–5 s | Close-up of the taskbar Wi-Fi "off" → Pragya waking up | "No internet. No smartphone. Just a Sama laptop." |
| 5–15 s | A3 form in Hindi, red phone box, spoken hint, green success | "Pragya AI teaches computer skills, step by step, in her own language." |
| 15–25 s | B2 answer → stars + spoken correction | "And helps her practise English for her first job interview." |
| 25–30 s | Teacher table with flags → Sama + Pragya logos | "Pragya AI by Sama. AI that works offline, for every student." |

Filming tips: 1366×768 screen recording (OBS, free) plus one phone shot of the student's hands and face (with consent). Use a headset mic in a quiet room. Use the **"Add 5 demo students"** button for the teacher shot so no real student data appears.

## 5. What happens when the primary concept arrives

1. Map each concept feature onto the screens above. Most new lessons are **content** (JSON + audio), not new code.
2. Run the [benchmark kit](../bench/README.md) on the weakest pilot laptop and lock the models (target: Qwen2.5-1.5B Q4_K_M on `llama-server`).
3. Replace the two simulated parts: wire the red mic button to offline STT, and wire B2/Help to the local LLM with the template fallback.
4. Package for Windows: small app installer plus a `models/` folder on the USB stick (see Architecture §9).

## 6. Questions for the team

- [ ] What are the "AI Labs" STT/TTS files exactly (model names, format, licence)?
- [ ] Do the pilot laptops have SSDs, and are the Hindi / English (India) Windows speech packs installed?
- [ ] Hindi only, or a regional language for the pilot state?
- [ ] Who approves the exact wording of the safety messages (Sama safeguarding lead)?
