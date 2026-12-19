"""
The desktop agent's brain: turns what a child says (Hindi, Hinglish or English) into
  1. a direct action ("notepad kholo", "volume up", "close this", "what is this?"), or
  2. a guided lesson on the real screen ("folder kaise banate hain?"): Pragati speaks each step,
     points at the real button, watches until the child does it, gives hints, and offers
     "Shall I do it for you?" if they are stuck, or
  3. an answer to a question (offline FAQ first, then the small model, always safety-checked).

Actions come only from these fixed rules, never from the language model, so a question can
never make the agent do something on the laptop (BRD: "restrict the model to set tasks").
"""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path

from . import winos
from .. import actions, paths

L2 = lambda en, hi: {"en": en, "hi": hi}  # noqa: E731


def norm(s: str) -> str:
    out = []
    for ch in str(s).lower():
        cat = unicodedata.category(ch)
        out.append(ch if cat[0] in "LMN" or ch == "'" else " ")
    return " " + " ".join("".join(out).split()) + " "


def has(text: str, words) -> bool:
    return any(norm(w) in text for w in words if w.strip())


# Small word lists (English, Roman Hindi, Hindi). Longer phrases are checked by `has` as whole words.

# Calling her by name alone ("AI Didi!") is a hello, not a question about computers.
# "english sikhao" / "अंग्रेज़ी बोलना सीखना है" means the Speak English course, not "talk to me in English".
# Same pattern as ENGLISH_COURSE in ui/js/core.js.
ENGLISH_COURSE = re.compile(
    r"(english|angrezi|अंग्रेज़ी|अंग्रेजी|इंग्लिश)\s*(?:\S+\s+)?(speaking|sikh|seekh|सीख|सिख|bolna|बोलना|padh|पढ़|पढ|course|lesson|पाठ|class|क्लास)"
    r"|learn(?:ing)?\s+english|english\s+speaking", re.I)

CALL_NAMES = {"ai didi", "ai दीदी", "एआई दीदी", "ए आई दीदी", "computer didi", "computer di", "कंप्यूटर दीदी", "कम्प्यूटर दीदी", "didi", "दीदी"}

W = {
    "stop": ["stop", "cancel", "ruko", "ruk jao", "bas", "band karo guide", "रुको", "बस", "रहने दो", "rehne do"],
    "next": ["next", "done", "i did it", "ho gaya", "kar liya", "aage", "हो गया", "कर लिया", "आगे", "skip"],
    "repeat": ["repeat", "again", "say again", "phir se", "dobara", "फिर से", "दोबारा", "kya bola"],
    "back": ["go back", "previous", "peeche", "पीछे"],
    "do_it": ["do it for me", "you do it", "for me", "mere liye", "मेरे लिए", "kar do", "कर दो", "tum karo", "तुम करो",
              "aap karo", "आप करो", "khud karo", "खुद करो", "kardo"],
    "unclear": ["samajh nahi", "samjha nahi", "samjhi nahi", "nahi samjha", "nahi samjhi", "समझ नहीं", "समझा नहीं",
                "समझी नहीं", "नहीं समझा", "नहीं समझी", "don't understand", "did not understand", "explain again",
                "phir se samjhao", "फिर से समझाओ", "aasan", "आसान"],
    "example": ["example", "udaharan", "उदाहरण", "एग्ज़ाम्पल", "jaise kya", "जैसे क्या", "for example"],
    "yes": ["yes", "yeah", "ok", "okay", "haan", "ha", "ji", "हाँ", "हां", "जी", "theek hai", "ठीक है", "sure"],
    "no": ["no", "nahi", "nahin", "नहीं", "mat", "later", "baad mein"],
    "how": ["how", "kaise", "कैसे", "sikhao", "सिखाओ", "teach", "show me", "dikhao", "दिखाओ", "batao", "बताओ", "samjhao", "समझाओ"],
    "open": ["open", "start", "launch", "run", "kholo", "khol do", "खोलो", "खोल दो", "chalao", "चलाओ", "shuru karo"],
    "close": ["close", "band karo", "band kar do", "बंद करो", "बंद कर दो", "hatao", "हटाओ", "exit", "quit"],
    "minimize": ["minimize", "minimise", "chhota karo", "छोटा करो", "neeche karo", "hide"],
    "maximize": ["maximize", "maximise", "full screen", "bada karo", "बड़ा करो", "poori screen"],
    "desktop": ["show desktop", "desktop dikhao", "डेस्कटॉप दिखाओ", "go to desktop", "desktop pe jao"],
    "switch": ["switch window", "next window", "dusri window", "दूसरी विंडो", "alt tab", "window badlo"],
    "volume": ["volume", "sound", "awaaz", "awaz", "आवाज़", "आवाज"],
    "brightness": ["brightness", "roshni", "रोशनी", "ujala", "उजाला", "light"],
    "up": ["up", "increase", "louder", "more", "badhao", "बढ़ाओ", "tez", "तेज़", "zyada", "ज़्यादा", "high"],
    "down": ["down", "decrease", "lower", "less", "kam", "कम", "dheere", "धीरे", "low", "softer"],
    "mute": ["mute", "chup", "चुप", "silent", "band"],
    "screenshot": ["screenshot", "screen shot", "स्क्रीनशॉट", "screen ki photo", "स्क्रीन की फ़ोटो"],
    "time": ["time", "samay", "समय", "kitne baje", "कितने बजे", "टाइम", "clock"],
    "date": ["date", "tareekh", "तारीख", "aaj kya din", "आज कौन सा दिन", "which day", "today"],
    "battery": ["battery", "बैटरी", "charge", "charging", "चार्ज"],
    "what": ["what is this", "what is on my screen", "where am i", "ye kya hai", "yeh kya hai", "यह क्या है", "ये क्या है",
             "main kahan hoon", "मैं कहाँ हूँ", "is screen par kya", "what am i looking at", "kya khula hai"],
    "search": ["search for", "search", "find", "dhundo", "ढूंढो", "ढूँढो", "khojo", "खोजो", "dhoondo"],
    "folder": ["new folder", "make a folder", "create a folder", "folder banao", "फ़ोल्डर बनाओ", "फोल्डर बनाओ", "folder bana do"],
    "lessons": ["lesson", "lessons", "padhai", "पढ़ाई", "seekhna", "सीखना", "learn", "class", "पाठ", "practice", "abhyas", "अभ्यास"],
    "help": ["what can you do", "what can i say", "help", "madad", "मदद", "tum kya kar sakti", "क्या कर सकती"],
    "hindi": ["hindi", "हिंदी", "hindi mein"],
    "english": ["english", "इंग्लिश", "angrezi", "अंग्रेज़ी", "english mein"],
    "thanks": ["thank", "thanks", "dhanyavad", "धन्यवाद", "shukriya", "शुक्रिया"],
    "hello": ["hello", "hi pragya", "namaste", "नमस्ते", "hey pragya"],
}
SEARCH_STRIP = W["search"] + ["karo", "करो", "for", "on computer", "computer mein", "कंप्यूटर में", "please", "pragya", "प्रगति"]
APP_TYPED = {"notepad": "notepad", "paint": "paint", "calculator": "calc", "files": "file explorer", "browser": "edge",
             "settings": "settings", "camera": "camera", "word": "word", "excel": "excel", "powerpoint": "powerpoint"}


class Agent:
    def __init__(self, content_dir: Path, os_, pointer, say, ui, *, ask=None, safety=None, store=None,
                 student=None, open_lessons=None, route_ai=None, explain_term=None, explain=None, log=print,
                 clock=time.monotonic, chat=None):
        self.content_dir = Path(content_dir)
        self.c = json.loads((self.content_dir / "agent.json").read_text(encoding="utf-8"))
        terms_path = self.content_dir / "tech_terms.json"
        self.terms = json.loads(terms_path.read_text(encoding="utf-8")).get("terms", []) if terms_path.is_file() else []
        self.os, self.pointer, self._say, self._ui = os_, pointer, say, ui
        self.ask, self.safety, self.store = ask, safety, store
        self.route_ai = route_ai
        self.chat = chat  # everyday talk (pragya/chat.py): feelings, about didi, dreams, goodbyes
        self.explain_term_fn = explain_term
        self.explain = explain  # (said, lang, mode, topic) -> {"ok","text"}: AI re-explanation, optional
        self.last_answer: dict | None = None  # what she answered last, for "समझ नहीं आया"
        self._tries = 0
        self.student = student or (lambda: None)  # -> {"id","name","lang","dir"} or None
        self.open_lessons = open_lessons or (lambda: None)
        self.log, self.clock = log, clock
        self.lang = "hi"
        self.pending = None  # an offer waiting for yes/no: ("tour",) or ("do_step",)
        self.live_task = None
        self.term_idx = -1
        self.guide: Runner | None = None
        self.how_told: dict[str, int] = {}
        self._lock = threading.RLock()
        self._ask_seq = 0
        self.app_names = sorted(((n, a) for a, v in self.c["apps"].items() for n in v["names"]), key=lambda x: -len(x[0]))

    # ------------------------------------------------------------ output helpers
    def _chat_scope(self) -> str:
        s = self.student()
        return f"{s['id'] if s else 'guest'}:desktop"

    def _name(self) -> str:
        """The name the child told didi today ("my name is Ganesh"), else the name on their profile."""
        told = self.chat.name_for(self._chat_scope()) if self.chat else ""
        s = self.student()
        return told or str((s or {}).get("name") or "").strip()

    def say(self, msg, **fmt):
        if isinstance(msg, dict):
            msg = {k: v.format(**fmt) if fmt else v for k, v in msg.items()}
        self._say(msg, self.lang)

    def tx(self, msg):
        return msg.get(self.lang) or msg.get("en", "") if isinstance(msg, dict) else str(msg)

    def app_label(self, app):
        return self.tx(self.c["apps"][app]["label"]) if app in self.c["apps"] else app

    def find_app(self, t):
        for name, app in self.app_names:
            if norm(name) in t:
                return app
        return None

    # ------------------------------------------------------------ main entry
    def intro_message(self, first_time: bool = True) -> dict:
        """What didi says when her window opens. With the talk content she introduces herself and asks the
        child's name (or class, if she knows the name): the start of a real conversation, not a menu."""
        if self.chat and getattr(self.chat, "_gk", None):
            return self.chat.greet(self._chat_scope(), self._name(), intro=True)["text"]
        s = self.student()
        name = (" " + s["name"]) if s else ""
        return L2(
            f"Namaste{name}! I am AI Didi, your friendly computer teacher. Choose where you want to start below, or tap the mic and talk to me!",
            f"नमस्ते{name}! मैं AI दीदी हूँ, तुम्हारी कंप्यूटर टीचर। नीचे से अपनी पसंद का विकल्प चुनो, या माइक दबाकर मुझसे बात करो!",
        )

    def greet(self, first_time: bool):
        msg = self.intro_message(first_time)
        if first_time and not (self.chat and getattr(self.chat, "_gk", None)):  # the talk asks the name instead
            self.pending = ("tour",)
            self.say(msg)
            self._ui({"mode": "offer", "yes": L2("Yes, show me", "हाँ, दिखाओ"), "no": L2("Not now", "अभी नहीं")})
        else:
            self.say(msg)
            self._ui({"mode": "idle"})

    def handle(self, text: str) -> str:
        """Returns the kind of thing that happened (for logs and tests)."""
        my_seq = getattr(self, "_handle_seq", 0) + 1
        self._handle_seq = my_seq
        with self._lock:
            if my_seq != self._handle_seq:
                return "cancelled"
            try:
                kind = self._handle(text)
            except Exception as e:  # noqa: BLE001 - never leave UI stuck in thinking/idle with no reply
                self.log(f"agent handle error: {e}")
                self._ui({"mode": "idle"})
                self.say(L2("No worries, let's try that once more — please ask again.",
                            "कोई बात नहीं, एक बार फिर से कोशिश करते हैं — अपना सवाल दोबारा पूछो।"))
                kind = "error"
        s = self.student()
        if self.store:
            try:
                self.store.log(s["id"] if s else None, "agent", {"kind": kind})
            except Exception:  # noqa: BLE001
                pass
        return kind

    def _handle(self, raw: str) -> str:
        t = norm(raw)
        if not t.strip():
            return "empty"
        if self.safety:
            flag = self.safety.check_input(raw)
            if flag:
                self.say(self.safety.messages[flag])
                return "safety"

        # 1. while a guide is running, short control words steer it
        if self.guide and self.guide.active:
            g = self.guide
            if has(t, W["stop"]):
                g.stop(L2("Okay, we stopped. Call me any time.", "ठीक है, रोक दिया। जब चाहो बुला लेना।"))
                return "guide_stop"
            if has(t, W["do_it"]) or (self.pending == ("do_step",) and has(t, W["yes"])):
                self.pending = None
                g.do_step()
                return "guide_do"
            if has(t, W["repeat"]):
                g.repeat()
                return "guide_repeat"
            if has(t, W["back"]):
                g.back()
                return "guide_back"
            if has(t, W["next"]) or has(t, W["yes"]):
                g.confirm()
                return "guide_next"
            # anything else falls through (e.g. a question in the middle of a guide)

        # 1a. during a live task: "सिखाओ" shows the steps, "हो गया" checks, "रुको" stops, "अगला" skips
        if self.live_task and len(t.split()) <= 5 and not (self.guide and self.guide.active):
            if has(t, W["stop"]):
                self.live_task = None
                self._ui({"mode": "idle"})
                self.say(L2("Okay, we stopped the task.", "ठीक है, टास्क रोक दिया।"))
                return "task_stop"
            if has(t, W["how"] + W["unclear"] + W["help"] + W["do_it"]):
                return self.task_guide()
            if has(t, W["next"][:3] + ["check", "जाँचो", "जांचो", "ho gaya", "हो गया", "kar liya", "कर लिया"]):
                return self.verify_live_task()
            if has(t, ["next task", "agla task", "अगला टास्क", "दूसरा काम", "skip"]):
                nxt = [m for m in self.missions if m["id"] not in self.missions_done() and m is not self.live_task]
                return self.start_live_task(nxt[0]["id"] if nxt else None)
            if has(t, W["repeat"]):
                self.say(self.live_task["goal"])
                return "task_repeat"

        # 1b. "समझ नहीं आया" / "example दो": explain the last answer again, simpler or with an example
        if self.last_answer and len(t.split()) <= 6:
            mode = "example" if has(t, W["example"]) else "simpler" if has(t, W["unclear"]) else None
            if mode:
                return self.explain_again(mode)

        # 2. a yes/no offer
        if self.pending and len(t.split()) <= 4:
            offer, self.pending = self.pending, None
            if has(t, W["yes"]):
                if offer == ("tour",):
                    return self.start_guide("desktop_tour")
                if offer[0] == "guide":
                    return self.start_guide(offer[1], **({"app": offer[2]} if len(offer) > 2 and offer[2] else {}))
                if offer[0] == "mission":
                    return self.start_live_task(offer[1])
            elif has(t, W["no"]) and offer[0] == "mission":  # after a Live Task: back to the lessons window
                self._ui({"mode": "idle"})
                self.open_lessons()
                return "back_to_lessons"
            elif has(t, W["no"]):
                self.say(L2("Okay. Tap me whenever you need me.", "ठीक है। जब ज़रूरत हो, मुझे दबाना।"))
                self._ui({"mode": "idle"})
                return "declined"
            else:
                self.pending = offer

        # 2b. the Speak English course (before "english" switches the language)
        if ENGLISH_COURSE.search(raw):
            self.open_lessons()
            self.say(L2("Great choice! I am opening your lessons. Tap Speak English, the pink one at the end.",
                        "बहुत बढ़िया! तुम्हारे पाठ खोल रही हूँ। आखिर में गुलाबी वाला “अंग्रेज़ी बोलना सीखो” दबाओ।"))
            return "lessons:english"

        # 3. instant language & greeting fast-path (0 ms, no LLM needed)
        if len(t.split()) <= 4 and has(t, W["hindi"]) and not has(t, W["english"]):
            self.lang = "hi"
            self.say(L2("Okay, I will speak Hindi.", "ठीक है, अब मैं हिंदी में बोलूँगी।"))
            return "lang"
        if len(t.split()) <= 4 and has(t, W["english"]) and not has(t, W["hindi"]):
            self.lang = "en"
            self.say(L2("Okay, I will speak English.", "ठीक है, अब मैं अंग्रेज़ी में बोलूँगी।"))
            return "lang"
        # "Hi, my name is Ganesh." / "मेरा नाम गणेश है": hello by name, remember it, keep the talk going.
        # A clear answer to didi's own question ("6 class mein") also goes to the talk, not to app names.
        if self.chat and (self.chat.find_name(raw) or self.chat.answers_question(raw, self._chat_scope())):
            talk = self.chat.reply(raw, self._name(), self._chat_scope())
            if talk:
                self.say(talk["text"])
                return "chat:" + talk["id"]
        if len(t.split()) <= 3 and (
            has(t, W["hello"] + ["hi", "hey", "हाय", "हेलो", "प्रगति", "प्रगड्या"])
            or ("प्रगति" in t or "pragati" in t)
            or t.strip(" ,!?।") in CALL_NAMES
        ):
            if self.chat and getattr(self.chat, "_gk", None):  # hello, then get to know the child: name, class, hobby, dream
                talk = self.chat.greet(self._chat_scope(), self._name())
                self.say(talk["text"])
                return "hello:" + talk["id"]
            nm = self._name()
            self.say(L2(f"Hi{', ' + nm if nm else ''}! Ask me any question, or say: open Notepad, Tech Terms, or Live Task!",
                        f"नमस्ते{', ' + nm if nm else ''}! मुझसे कोई भी सवाल पूछो, या बोलो: नोटपैड खोलो, कंप्यूटर शब्द, या लाइव टास्क!"))
            return "hello"
        if len(t.split()) <= 3 and has(t, W["thanks"]):
            self.say(L2("You are welcome! Keep learning.", "कोई बात नहीं! सीखते रहो।"))
            return "thanks"

        how = has(t, W["how"])
        for_me = has(t, W["do_it"])
        app = self.find_app(t)

        # 4. "teach me": guided practice on the real screen
        if how and app and app != "lessons" and not for_me:
            return self.start_guide("open_app", app=app)
        if how or has(t, ["tour", "laptop dikhao", "लैपटॉप दिखाओ", "show me around"]):
            g = self.match_guide(t)
            if g:
                return self.start_guide(g)

        # 5. direct commands
        if has(t, W["what"]):
            return self.explain_screen()
        if (app == "lessons" or (has(t, W["lessons"]) and len(t.split()) <= 5 and not how)) and has(t, W["open"] + ["पाठ खोलो", "open lessons", "start learning"]):
            self.open_lessons()
            self.say(L2("Opening your lessons.", "तुम्हारे पाठ खोल रही हूँ।"))
            return "lessons"
        if app and (has(t, W["open"]) or len(t.split()) <= 2) and not has(t, W["close"]):
            return self.open_app(app)
        if has(t, W["close"]) and not has(t, W["volume"]):
            return self.window("close", app)
        if has(t, W["minimize"]):
            return self.window("minimize", app)
        if has(t, W["maximize"]):
            return self.window("maximize", app)
        if has(t, W["desktop"]):
            self.os.keys("win", "d")
            self.say(L2("Here is the desktop. Shortcut: Windows key and D.", "यह रहा डेस्कटॉप। शॉर्टकट: Windows बटन और D।"))
            return "desktop"
        if has(t, W["switch"]):
            self.os.keys("alt", "tab")
            self.say(L2("Switched. Shortcut: Alt and Tab.", "बदल दिया। शॉर्टकट: Alt और Tab।"))
            return "switch"
        if has(t, W["volume"]) or has(t, ["mute", "unmute", "chup ho jao", "चुप हो जाओ"]):
            return self.volume(t)
        if has(t, W["brightness"]):
            return self.brightness(t)
        if has(t, W["screenshot"]):
            if for_me:
                self.os.keys("win", "shift", "s")
                self.say(L2("Now drag a box around what you want.", "अब जो चाहिए उसके चारों ओर डिब्बा खींचो।"))
                return "screenshot"
            return self.start_guide("screenshot")
        if has(t, W["folder"]):
            return self.make_folder() if for_me else self.start_guide("make_folder")
        if has(t, W["search"]):
            q = self.search_query(raw)
            if q:
                if for_me:
                    self.os.keys("win")
                    time.sleep(0.6)
                    self.os.type_text(q)
                    self.say(L2(f"I searched for {q}. Press Enter to open the top result.", f"मैंने {q} ढूँढा। सबसे ऊपर वाला खोलने के लिए Enter दबाओ।"))
                    return "search_done"
                return self.start_guide("search_computer", query=q)
        if has(t, W["time"]) and not has(t, W["date"]):
            now = datetime.now()
            self.say(L2(f"It is {now.strftime('%I:%M %p').lstrip('0')}. The clock is at the bottom right of the screen.",
                        f"अभी {now.hour % 12 or 12} बजकर {now.minute} मिनट हुए हैं। घड़ी स्क्रीन पर नीचे दाईं ओर है।"))
            return "time"
        if has(t, W["date"]):
            now = datetime.now()
            days_hi = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]
            months_hi = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
            self.say(L2(f"Today is {now.strftime('%A')}, {now.day} {now.strftime('%B %Y')}.",
                        f"आज {days_hi[now.weekday()]} है, {now.day} {months_hi[now.month - 1]} {now.year}।"))
            return "date"
        if has(t, W["battery"]):
            b = self.os.battery()
            if not b:
                self.say(L2("I cannot read the battery on this computer.", "इस कंप्यूटर पर मैं बैटरी नहीं पढ़ पा रही।"))
            else:
                p, c = b["percent"], b["charging"]
                self.say(L2(f"The battery is {p} percent{', and charging' if c else ''}." + (" Please plug in the charger." if p < 20 and not c else ""),
                            f"बैटरी {p} प्रतिशत है{', और चार्ज हो रही है' if c else ''}।" + (" कृपया चार्जर लगाओ।" if p < 20 and not c else "")))
            return "battery"
        if has(t, W["help"]) and len(t.split()) <= 6:
            self.say(L2("You can say: open Notepad, close this, volume up, what is this, how do I make a folder, show me my laptop, or open my lessons.",
                        "तुम बोल सकते हो: नोटपैड खोलो, इसे बंद करो, आवाज़ बढ़ाओ, यह क्या है, फ़ोल्डर कैसे बनाते हैं, लैपटॉप दिखाओ, या मेरे पाठ खोलो।"))
            self._ui({"mode": "help"})
            return "help"
        if has(t, W["thanks"]) and len(t.split()) <= 4:
            self.say(L2("You are welcome! Keep learning.", "कोई बात नहीं! सीखते रहो।"))
            return "thanks"
        if has(t, W["hello"]) and len(t.split()) <= 3:
            self.say(L2("Hello! What do you want to do?", "नमस्ते! क्या करना है?"))
            return "hello"
        if how:  # "how do I ..." that no guide covers: answer it as a question
            pass

        # 5b. everyday talk ("डर लग रहा है", "tum kaun ho", "mujhe doctor banna hai"): instant, before the AI
        if self.chat:
            talk = self.chat.reply(raw, self._name(), self._chat_scope())
            if talk:
                self.say(talk["text"])
                return "chat:" + talk["id"]

        # 6. AI Intent & Tool Router: only run for command-like inputs (never for questions, so questions go straight to fast FAQ / online AI in <2s).
        is_plain_q = "?" in raw or has(t, ["what", "who", "when", "where", "why", "which", "how", "kya", "kaun", "kab", "kahan", "kyon", "kaise", "क्या", "कौन", "कब", "कहाँ", "क्यों", "कैसे", "किस", "क्योंकि", "बताओ", "समझाओ"])
        has_cmd_cue = has(t, ["open", "launch", "start", "close", "quit", "exit", "minimize", "minimise", "maximize", "maximise", "volume", "sound", "mute", "bright", "screenshot", "folder", "search", "find", "lesson", "kholo", "khol", "band", "chalu", "chala", "badhao", "kam", "khinch", "banao", "dhund", "paath", "खोलो", "खोल", "बंद", "चलाओ", "बढ़ाओ", "कम", "स्क्रीनशॉट", "फ़ोल्डर", "ढूँढ", "खोज", "पाठ"])
        if self.route_ai and not is_plain_q and has_cmd_cue:
            ctx = (self.os.foreground() or {}).get("title", "")
            ai_route = self.route_ai(raw, self.lang, ctx)
            if ai_route:
                res = self._execute_ai_action(ai_route, raw)
                if res is not None:
                    return res

        # 7. a question: FAQ first, then the model (local or online /ask), both safety-checked. No actions.
        return self.answer(raw)

    def _execute_ai_action(self, route: dict, raw: str) -> str | None:
        """Execute a whitelisted action chosen by the local LLM router."""
        action = route.get("action", "")
        target = route.get("target", "")
        reply = route.get("reply", "")

        if action == "answer_question":
            return self.answer(raw)
        if action == "open_lessons":
            t_low = norm(raw)
            if not has(t_low, W["open"] + ["पाठ खोलो", "open lessons", "start learning", "padhai shuru"]):
                return self.answer(raw)
            self.open_lessons()
            self.say(reply or L2("Opening your lessons.", "तुम्हारे पाठ खोल रही हूँ।"))
            return "lessons"
        if action == "open_app" and target:
            t_low = norm(raw)
            if not has(t_low, ["open", "launch", "start", "kholo", "khol", "chalu", "chala", "खोलो", "खोल", "चलाओ"]) or has(t_low, ["about", "ke baare", "baare mein", "padhna", "seekhna", "learn", "kya hai", "what is", "explain", "samjhao"]):
                return self.answer(raw)
            return self.open_app(target)
        if action in ("close_app", "minimize_app", "maximize_app"):
            op = action.replace("_app", "")
            return self.window(op, target or None)
        if action in ("volume_up", "volume_down", "mute"):
            return self.volume("mute" if action == "mute" else ("down" if action == "volume_down" else "up"))
        if action in ("brightness_up", "brightness_down"):
            return self.brightness("down" if action == "brightness_down" else "up")
        if action == "screenshot":
            self.os.keys("win", "shift", "s")
            self.say(reply or L2("Now drag a box around what you want.", "अब जो चाहिए उसके चारों ओर डिब्बा खींचो।"))
            return "screenshot"
        if action == "make_folder":
            return self.make_folder()
        if action == "search_computer" and target:
            if not has(norm(raw), W["search"]):
                return self.answer(raw)
            self.os.keys("win")
            time.sleep(0.6)
            self.os.type_text(target)
            self.say(reply or L2(f"I searched for {target}.", f"मैंने {target} ढूँढा।"))
            return "search_done"
        if action == "start_guide" and target:
            return self.start_guide(target)
        if action == "explain_screen":
            return self.explain_screen()
        if action == "explain_term":
            return self.explain_tech_term(target or raw)
        if action == "set_language" and target in ("hi", "en"):
            self.lang = target
            self.say(reply or L2("Okay, I will speak English.", "ठीक है, अब मैं हिंदी में बोलूँगी।"))
            return "lang"
        if action in ("time", "date", "battery"):
            return self._handle_sys_info(action)
        return None

    def _handle_sys_info(self, action: str) -> str:
        if action == "time":
            now = datetime.now()
            self.say(L2(f"It is {now.strftime('%I:%M %p').lstrip('0')}.",
                        f"अभी {now.hour % 12 or 12} बजकर {now.minute} मिनट हुए हैं।"))
            return "time"
        if action == "date":
            now = datetime.now()
            days_hi = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]
            months_hi = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
            self.say(L2(f"Today is {now.strftime('%A')}, {now.day} {now.strftime('%B %Y')}.",
                        f"आज {days_hi[now.weekday()]} है, {now.day} {months_hi[now.month - 1]} {now.year}।"))
            return "date"
        b = self.os.battery()
        if not b:
            self.say(L2("I cannot read the battery on this computer.", "इस कंप्यूटर पर मैं बैटरी नहीं पढ़ पा रही।"))
        else:
            p, c = b["percent"], b["charging"]
            self.say(L2(f"The battery is {p} percent{', and charging' if c else ''}.",
                        f"बैटरी {p} प्रतिशत है{', और चार्ज हो रही है' if c else ''}।"))
        return "battery"

    # ------------------------------------------------------------ tech terms & live screen tasks
    MISSION_HINT_AFTER = 30  # seconds without progress before a hint (then again, then the guide is offered)

    def _practice_dir(self) -> Path:
        s = self.student()
        if s and s.get("dir"):
            d = Path(s["dir"])
        else:
            d = paths.student_folder("Student", "guest")
        d.mkdir(parents=True, exist_ok=True)
        return d

    def explain_tech_term(self, query: str) -> str:
        q = f" {norm(query).strip()} "
        for t in self.terms:  # our written explanation first (whole words: "ai" is not in "paint")
            if any(f" {norm(k).strip()} " in q for k in t.get("keys", [])):
                self._explained(t)
                self.say(t["say"])
                return "tech_term"
        if self.explain_term_fn:
            res = self.explain_term_fn(query, self.lang)
            if res.get("source") in ("glossary", "ai"):
                self.last_answer, self._tries = {**res, "source": "faq"}, 0
                self.say(res["text"])
                return "tech_term"
        return self.answer(query)

    def _explained(self, t: dict) -> None:
        """Remember a glossary word, so "समझ नहीं आया" / "example दो" work on it."""
        self.last_answer = {"text": t["say"], "simple": t.get("simple"), "example": t.get("example"), "source": "faq"}
        self._tries = 0

    def start_tech_terms(self, idx: int = 0) -> str:
        if not self.terms:
            return "none"
        self.term_idx = idx % len(self.terms)
        t = self.terms[self.term_idx]
        msg = t["say"]  # always the written line (an AI version once said nonsense about "cursor")
        self._explained(t)
        self._ui({
            "mode": "terms",
            "id": t["id"],
            "title": t["title"],
            "text": msg,
            "step": self.term_idx + 1,
            "total": len(self.terms),
        })
        self.say(msg)
        return "tech_terms"

    def next_tech_term(self) -> str:
        return self.start_tech_terms(0 if self.term_idx < 0 else self.term_idx + 1)

    # ---- missions: real work on the real laptop, watched automatically
    @property
    def missions(self) -> list[dict]:
        return self.c.get("missions", [])

    def _mission_file(self) -> Path:
        return paths.data_dir() / "missions.json"

    def missions_done(self) -> set[str]:
        try:
            data = json.loads(self._mission_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        done = set(data.get(str(self._practice_dir()), []))
        s = self.student()
        if s and self.store:
            try:
                prog = self.store.progress(s["id"])
                done |= {k.split(":", 1)[1] for k, v in prog.items()
                         if k.startswith("mission:") and v.get("status") == "done"}
            except Exception:  # noqa: BLE001
                pass
        return done

    def missions_status(self) -> list[dict]:
        done = self.missions_done()
        return [{"id": m["id"], "title": m["title"], "goal": m["goal"],
                 "level": m.get("level", 1), "done": m["id"] in done}
                for m in self.missions]

    def _mark_done(self, mid: str) -> None:
        f = self._mission_file()
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        key = str(self._practice_dir())
        data[key] = sorted(set(data.get(key, [])) | {mid})
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError as e:
            self.log(f"missions: {e}")
        s = self.student()
        if s and self.store:
            try:
                self.store.record_attempt(s["id"], f"mission:{mid}", True, 3, {"source": "live_task"})
            except Exception as e:  # noqa: BLE001
                self.log(f"missions store: {e}")

    def next_mission(self) -> dict | None:
        done = self.missions_done()
        todo = [m for m in self.missions if m["id"] not in done]
        return min(todo, key=lambda m: m.get("level", 1)) if todo else None

    def start_live_task(self, task_id: str | None = None) -> str:
        task = next((m for m in self.missions if m["id"] == task_id), None) or self.next_mission()
        if not task:
            self.say(L2("You finished every live task! Ask your teacher for a new challenge.",
                        "तुमने सारे लाइव टास्क पूरे कर लिए! टीचर से नया काम माँगो।"))
            self._ui({"mode": "done"})
            return "missions_done"
        pdir = self._practice_dir()
        res = actions.check(task["check"], pdir)
        if res.get("ok") and task["check"]["type"] != "app_open":  # done before: start fresh so it is real work
            self._clear_mission(task, pdir)
        setup = task.get("setup", {})
        if setup.get("make_folder"):
            (pdir / setup["make_folder"]).mkdir(exist_ok=True)
        if setup.get("make_file"):
            f = pdir / setup["make_file"]
            if not f.exists():
                f.write_text("Pragati practice file.\n", encoding="utf-8")
        real = self.os.real or type(self.os).__name__ != "DevOS"
        if setup.get("open_folder") and real:
            (self.os.open_folder if self.os.real else actions.open_folder)(pdir)
        if setup.get("open_app") and real:
            (self.os.open_app if self.os.real else actions.open_app)(setup["open_app"])
        self.live_task = task
        self._task_t0, self._task_hints = self.clock(), 0
        done, total = len(self.missions_done()), len(self.missions)
        self._ui({"mode": "task", "title": task["title"], "text": task["goal"], "path": str(pdir),
                  "step": done + 1, "total": total, "can_guide": bool(task.get("guide"))})
        self.say(task["goal"])
        self.say(L2("I am watching. When you finish, I will know.", "मैं देख रही हूँ। काम पूरा होते ही मुझे पता चल जाएगा।"))
        if not getattr(self, "_task_thread", None) or not self._task_thread.is_alive():
            self._task_thread = threading.Thread(target=self._watch_task, daemon=True, name="mission")
            self._task_thread.start()
        return "live_task"

    def _clear_mission(self, task: dict, pdir: Path) -> None:
        import shutil
        for rel in (task["check"].get("path"),):
            if not rel:
                continue
            p = actions._find_case_insensitive(pdir, rel)
            if p and p.is_dir() and not any(p.iterdir()):
                p.rmdir()
            elif p and p.is_file() and task["check"]["type"] in ("renamed", "moved"):
                shutil.move(str(p), str(pdir / task["check"]["from"]))

    def _watch_task(self) -> None:
        """Look at the student's folder / windows every second and a half: tick on success, hints when stuck."""
        while self.live_task:
            time.sleep(1.5)
            try:
                with self._lock:
                    task = self.live_task
                    if not task:
                        return
                    if actions.check(task["check"], self._practice_dir()).get("ok"):
                        self._task_passed(task)
                        return
                    if self.guide and self.guide.active:  # the step-by-step guide is helping: no extra hints
                        self._task_t0 = self.clock()
                        continue
                    if self.clock() - self._task_t0 > self.MISSION_HINT_AFTER * (self._task_hints + 1):
                        self._task_hint(task)
            except Exception as e:  # noqa: BLE001
                self.log(f"mission watch: {e}")

    def _task_hint(self, task: dict) -> None:
        hints = task.get("hints", [])
        n = self._task_hints
        self._task_hints += 1
        if n < len(hints):
            self.say(hints[n])
        elif task.get("guide") and self.pending is None:
            self.pending = ("guide", task["guide"], task.get("guide_app"))
            self.say(L2("Shall I show you step by step? Say yes, or say: teach me.",
                        "क्या मैं एक-एक कदम करके दिखाऊँ? बोलो हाँ, या बोलो सिखाओ।"))
        elif n == len(hints) + 1:
            self.say(L2("Take your time. If you are stuck, ask your teacher or a friend.",
                        "आराम से करो। अटक जाओ तो टीचर या दोस्त से पूछ लो।"))

    def _task_passed(self, task: dict) -> None:
        self.live_task = None
        if self.guide and self.guide.active:
            self.guide.stop(None)
        self._mark_done(task["id"])
        self._ui({"mode": "tick"})
        nxt = self.next_mission()
        self.say(L2("Well done! You did it yourself on a real laptop!", "शाबाश! तुमने असली लैपटॉप पर यह खुद कर लिया!"))
        if nxt:
            self.pending = ("mission", nxt["id"])
            self._ui({"mode": "offer", "yes": L2("Next task", "अगला टास्क"), "no": L2("Back to lessons", "पाठ पर वापस")})
            self.say(L2(f"Next: {nxt['title']['en']}. Shall we start, or go back to your lessons?",
                        f"अगला काम: {nxt['title']['hi']}। शुरू करें, या पाठ पर वापस चलें?"))
        else:
            self._ui({"mode": "done"})
            self.say(L2("That was the last live task. You are a laptop champion!", "यह आख़िरी लाइव टास्क था। तुम लैपटॉप चैंपियन हो!"))
            threading.Timer(5.0, self.open_lessons).start()  # let her finish the cheer, then back to the lessons

    def task_guide(self) -> str:
        """'सिखाओ' during a mission: the pointer guide shows each step; the mission keeps watching."""
        task = self.live_task
        if not task or not task.get("guide"):
            if task and task.get("hints"):
                self.say(task["hints"][min(self._task_hints, len(task["hints"]) - 1)])
                return "task_hint"
            return "none"
        return self.start_guide(task["guide"], **({"app": task["guide_app"]} if task.get("guide_app") else {}))

    def verify_live_task(self) -> str:
        task = self.live_task
        if not task:
            return "none"
        res = actions.check(task["check"], self._practice_dir())
        if res.get("ok"):
            self._task_passed(task)
            return "task_passed"
        hint = {"outside student folder": L2("Save it inside your own folder.", "इसे अपने फ़ोल्डर के अंदर सेव करो।"),
                "old one still there": L2("The old one is still there. Change that same file.", "पुरानी फ़ाइल अब भी वहीं है। उसी फ़ाइल का नाम बदलो।")}
        self.say(hint.get(res.get("detail"), L2("Not done yet. Try again, I am watching.", "अभी नहीं हुआ। फिर कोशिश करो, मैं देख रही हूँ।")))
        return "task_retry"

    # ------------------------------------------------------------ actions
    def open_app(self, app):
        if app == "lessons":
            self.open_lessons()
            return "lessons"
        if not self.os.installed(app):
            self.say(L2(f"{self.app_label(app)} is not on this laptop.", f"{self.app_label(app)} इस लैपटॉप में नहीं है।"))
            return "not_installed"
        ok = self.os.open_app(app)
        label = self.app_label(app)
        if not ok:
            self.say(L2(f"I could not open {label}.", f"मैं {label} नहीं खोल पाई।"))
            return "open_failed"
        n = self.how_told.get(app, 0)
        self.how_told[app] = n + 1
        how = self.c["apps"][app].get("how") or {}
        tip = (" " + how["en"]) if n < 2 and how.get("en") else ""
        tip_hi = (" " + how["hi"]) if n < 2 and how.get("hi") else ""
        self.say(L2(f"Opening {label}.{tip}", f"{label} खोल रही हूँ।{tip_hi}"))
        return "open"

    def window(self, op, app=None):
        hwnd = self.os.find_app_window(app) if app and app != "lessons" else None
        info = self.os.last_user_window()
        hwnd = hwnd or info.get("hwnd")
        if not hwnd or info.get("cls") in ("Progman", "WorkerW", "Shell_TrayWnd"):
            self.say(L2("There is no window to do that to. Open an app first.", "ऐसी कोई विंडो खुली नहीं है। पहले कोई ऐप खोलो।"))
            return "no_window"
        self.os.window_op(hwnd, op)
        msg = {
            "close": L2("Closed. You can also click the cross at the top right.", "बंद कर दिया। तुम ऊपर दाईं ओर क्रॉस पर भी क्लिक कर सकते हो।"),
            "minimize": L2("Done. It is waiting on the taskbar at the bottom.", "हो गया। वह नीचे टास्कबार में है।"),
            "maximize": L2("Now it fills the screen. The square button at the top right does the same.", "अब पूरी स्क्रीन पर है। ऊपर दाईं ओर चौकोर बटन भी यही करता है।"),
        }[op]
        self.say(msg)
        return op

    def volume(self, t):
        if has(t, W["mute"]) and not has(t, W["up"]):
            self.os.keys("vol_mute")
            self.say(L2("Sound is off. Say volume up to turn it on.", "आवाज़ बंद। चालू करने के लिए बोलो आवाज़ बढ़ाओ।"))
            return "mute"
        up = not has(t, W["down"])
        for _ in range(5):  # each press is 2%
            self.os.keys("vol_up" if up else "vol_down")
        self.say(L2("Louder." if up else "Softer.", "आवाज़ बढ़ा दी।" if up else "आवाज़ कम कर दी।"))
        return "volume_up" if up else "volume_down"

    def brightness(self, t):
        up = not has(t, W["down"])
        v = self.os.set_brightness(20 if up else -20)
        if v is None:
            self.say(L2("I cannot change the brightness on this screen. Try the keys with a sun picture.", "इस स्क्रीन की रोशनी मैं नहीं बदल पा रही। सूरज वाली तस्वीर के बटन आज़माओ।"))
        else:
            self.say(L2(f"Brightness is now {v} percent.", f"रोशनी अब {v} प्रतिशत है।"))
        return "brightness"

    def make_folder(self):
        s = self.student()
        if not s:
            self.say(L2("Open your lessons and choose your name first, so I know where your folder is.", "पहले अपने पाठ खोलकर अपना नाम चुनो, ताकि मुझे तुम्हारा फ़ोल्डर पता हो।"))
            return "no_student"
        base = Path(s["dir"])
        name, i = "New folder", 2
        while (base / name).exists():
            name, i = f"New folder ({i})", i + 1
        (base / name).mkdir(parents=True)
        self.os.open_folder(base)
        self.say(L2(f"I made a folder called {name} in your folder. Right-click it and choose Rename to change its name.",
                    f"मैंने तुम्हारे फ़ोल्डर में {name} नाम का फ़ोल्डर बनाया। नाम बदलने के लिए उस पर राइट-क्लिक करके Rename चुनो।"))
        return "folder_made"

    def search_query(self, raw):
        t = norm(raw)
        for w in sorted(SEARCH_STRIP + W["do_it"], key=len, reverse=True):
            t = t.replace(norm(w), " ")
        return " ".join(t.split())[:40]

    def explain_screen(self):
        tips = self.c["app_tips"]
        if self.os.start_open():
            self.say(tips["start"])
            return "explain"
        w = self.os.last_user_window()
        proc, title, cls = w.get("process", ""), w.get("title", ""), w.get("cls", "")
        if not w.get("hwnd") or cls in ("Progman", "WorkerW", "Shell_TrayWnd"):
            self.say(tips["desktop"])
            return "explain"
        for app, (procs, words) in winos.WINDOW_MATCH.items():
            if proc in procs or any(x in title.lower() for x in words):
                if app == "files" and cls != "CabinetWClass":
                    continue
                self.say(tips.get(app, tips["unknown"]), title=title)
                return "explain"
        self.say(tips["unknown"], title=title or "?")
        return "explain"

    def answer(self, question):
        if not self.ask:
            self.say(L2("I am not sure. Ask me how to do something on the laptop.", "मुझे पक्का नहीं पता। मुझसे लैपटॉप पर कोई काम करने का तरीका पूछो।"))
            return "unknown"
        seq = getattr(self, "_ask_seq", 0) + 1
        self._ask_seq = seq
        hseq = getattr(self, "_handle_seq", 0)
        w = self.os.last_user_window()
        res = self.ask(question, self.lang, w.get("title", ""),
                       on_think=lambda: seq == self._ask_seq and self._ui({"mode": "thinking", "text": L2("Thinking...", "सोच रही हूँ...")}))
        if seq != self._ask_seq or hseq != getattr(self, "_handle_seq", 0):
            return "cancelled"
        text = res["text"]
        gid = (res.get("show") or {}).get("guide")
        if gid and any(g["id"] == gid for g in self.c["guides"]):
            # make it interactive: offer to walk the student through it on the real screen (one message)
            ask = L2("Shall I show you on your laptop?", "क्या मैं तुम्हें लैपटॉप पर करके दिखाऊँ?")
            text = ({k: f"{v} {ask[k]}" for k, v in text.items()} if isinstance(text, dict)
                    else f"{text} {ask[self.lang]}")
            self.pending = ("guide", gid)
            self._ui({"mode": "offer", "yes": L2("Yes, show me", "हाँ, दिखाओ"), "no": L2("Not now", "अभी नहीं")})
        self.last_answer = res if res.get("source") in ("faq", "school", "syllabus", "ai") else None
        self._tries = 0
        self.say(text)
        return "answer:" + res.get("source", "")

    def explain_again(self, mode: str) -> str:
        res = self.last_answer or {}
        line = res.get("example") if mode == "example" else [res.get("simple"), res.get("example")][min(self._tries, 1)]
        if mode != "example":
            self._tries += 1
        if not line and self.explain:
            r = self.explain(self.tx(res.get("text") or ""), self.lang, mode, "")
            line = r.get("text") if r.get("ok") else None
        if not line:
            line = L2("Let me say it slowly. If it is still hard, ask your teacher.",
                      "चलो, धीरे से बोलती हूँ। फिर भी मुश्किल लगे, तो टीचर से पूछो।")
            self.say(line)
            self.say(res.get("text") or "")
            return "explain:slow"
        self.say(line)
        return "explain:" + mode

    # ------------------------------------------------------------ guides
    def match_guide(self, t):
        best, best_len = None, 0
        for g in self.c["guides"]:
            for k in g.get("keys", []):
                nk = norm(k)
                if nk.strip() and nk in t and len(nk) > best_len:
                    best, best_len = g["id"], len(nk)
        return best

    def start_guide(self, gid, **slots):
        g = next((x for x in self.c["guides"] if x["id"] == gid), None)
        if not g:
            return "no_guide"
        if self.guide and self.guide.active:
            self.guide.stop(None)
        s = self.student()
        app = slots.get("app") or g.get("default_app")
        slots.setdefault("query", "")
        slots["app_id"] = app
        slots["app"] = self.app_label(app) if app else ""
        slots["typed"] = APP_TYPED.get(app, app or "")
        slots["name"] = (s["name"] if s else ("your name" if self.lang == "en" else "अपना नाम"))
        self.guide = Runner(self, g, slots)
        self.guide.start()
        return "guide:" + gid


class Runner:
    """Plays one guide on the real screen. Its tick() is called about twice a second."""
    HINT_AFTER = 20

    def __init__(self, agent: Agent, guide: dict, slots: dict):
        self.a, self.g, self.slots = agent, guide, slots
        self.os = agent.os
        self.i = 0
        self.active = False
        self.target = None
        self.did = False
        self.base_listing: set[str] = set()
        self._thread = None

    # ---- lifecycle
    def start(self):
        self.active = True
        setup = self.g.get("setup", {})
        s = self.a.student()
        self.dir = Path(s["dir"]) if s else None
        if setup.get("open_folder"):
            if not self.dir:
                self.a.say(L2("Open your lessons and choose your name first, so I know which folder is yours.", "पहले अपने पाठ खोलकर अपना नाम चुनो, ताकि मुझे पता हो कि कौन सा फ़ोल्डर तुम्हारा है।"))
                self.active = False
                return
            self.dir.mkdir(parents=True, exist_ok=True)
            self.base_listing = self._listing()
            self.os.open_folder(self.dir)
        if setup.get("open_app"):
            self.slots["app_id"] = setup["open_app"]
            self.target = self.os.find_app_window(setup["open_app"])
            if not self.target:
                self.os.open_app(setup["open_app"])
        self.a._ui({"mode": "guide", "title": self.fmt(self.g["title"]), "total": len(self.g["steps"])})
        self.begin_step()
        if not self._thread:
            self._thread = threading.Thread(target=self._loop, daemon=True, name="guide")
            self._thread.start()

    def _loop(self):
        while self.active:
            try:
                with self.a._lock:
                    self.tick()
            except Exception as e:  # noqa: BLE001
                self.a.log(f"guide tick: {e}")
            time.sleep(0.5)

    def stop(self, msg):
        self.active = False
        self.a.pointer.hide()
        self.a.pending = None
        if msg:
            self.a.say(msg)
        self.a._ui({"mode": "idle"})

    # ---- steps
    @property
    def step(self):
        return self.g["steps"][self.i]

    def fmt(self, msg):
        return {k: v.format(**self.slots) for k, v in msg.items()}

    def begin_step(self):
        st = self.step
        self.t0 = self.a.clock()
        self.hints = 0
        self.force_fails = 0
        self.did = False
        self.asked_try = False
        self.clip0 = self.os.clipboard_seq()
        self.fg0 = self.os.foreground().get("hwnd")
        self.listing0 = self._listing()
        rect = self._point(st)
        if st.get("point") and not rect and st.get("skip_if_no_point"):
            return self.advance(silent=True)
        self.a.say(self.fmt(st["say"]))
        self.a._ui({"mode": "guide", "title": self.fmt(self.g["title"]), "step": self.i + 1, "total": len(self.g["steps"]),
                    "text": self.fmt(st["say"]), "can_do": bool(st.get("do")), "confirm": st["wait"]["type"].startswith("confirm")})

    def _point(self, st):
        name = st.get("point")
        if not name:
            self.a.pointer.hide()
            return None
        rect = self.os.anchor(name, self.target)
        if rect:
            self.a.pointer.show(rect, "👆 " + ("यहाँ" if self.a.lang == "hi" else "Here"))
        else:
            self.a.pointer.hide()
        return rect

    def advance(self, silent=False):
        self.a.pending = None
        if not silent:
            self.a._ui({"mode": "tick"})
        if self.i + 1 >= len(self.g["steps"]):
            self.active = False
            self.a.pointer.hide()
            s = self.a.student()
            if self.a.store:
                try:
                    self.a.store.log(s["id"] if s else None, "guide_done", {"guide": self.g["id"]})
                    if s and self.g["id"] == "desktop_tour":
                        self.a.store.record_attempt(s["id"], "guide:desktop_tour", True, 3, {"source": "tour"})
                except Exception:  # noqa: BLE001
                    pass
            task = self.a.live_task
            if task:
                res = actions.check(task["check"], self.a._practice_dir())
                if res.get("ok"):
                    self.a._task_passed(task)
                    return
                done, total = len(self.a.missions_done()), len(self.a.missions)
                self.a._ui({
                    "mode": "task", "title": task["title"], "text": task["goal"],
                    "path": str(self.a._practice_dir()), "step": done + 1, "total": total,
                    "can_guide": bool(task.get("guide")),
                })
                return
            self.a._ui({"mode": "done", "title": self.fmt(self.g["title"])})
            return
        self.i += 1
        self.begin_step()

    # ---- commands from the child
    def confirm(self):
        """The child says "done". If Pragati cannot see it (or asked twice), trust the child and move on."""
        self.did = True
        typ = self.step["wait"]["type"]
        if typ == "seconds" or not self.os.real or self.force_fails >= 1:
            self.advance()
            return
        if not self.check_now(force_confirm=True):
            self.force_fails += 1

    def repeat(self):
        self.a.say(self.fmt(self.step["say"]))
        self._point(self.step)

    def back(self):
        self.i = max(0, self.i - 1)
        self.begin_step()

    def do_step(self):
        """'Do it for me': Pragati does this one step, so the child sees how it is done."""
        st = self.step
        if not st.get("do"):
            self.a.say(L2("This one you have to do yourself. I will wait.", "यह तुम्हें खुद करना होगा। मैं इंतज़ार करूँगी।"))
            return
        # Didi guides, she does not do the work: before the child has had a go, she asks them to try first.
        if self.hints == 0 and not self.asked_try:
            self.asked_try = True
            self.a.say(L2("Will you try it yourself first? If it is still hard, press do it again and I will show you.",
                          "पहले तुम खुद कोशिश करोगे? फिर भी मुश्किल लगे, तो दोबारा 'तुम करो' दबाना, मैं करके दिखाऊँगी।"))
            return
        target = self.target or self.a.os.last_user_window().get("hwnd")
        for act in st["do"]:
            # Keys go to the window the child was using, except while the Start menu is open
            # (typing a search) and for Windows/Esc, which work anywhere.
            to_app = not self.os.start_open() and not ("keys" in act and act["keys"][0] in ("win", "esc"))
            if to_app and ("keys" in act or "type" in act):
                self.os.focus(target)
            if "keys" in act:
                self.os.keys(*act["keys"])
            elif "type" in act:
                self.os.type_text(act["type"].format(**self.slots))
            elif "mkdir" in act and self.dir:
                (self.dir / act["mkdir"]).mkdir(exist_ok=True)
            elif "rename_new" in act and self.dir:
                src = self.dir / "New folder"
                dst = self.dir / act["rename_new"]
                if src.is_dir() and not dst.exists():
                    src.rename(dst)
            elif "window" in act and target:
                self.os.window_op(target, act["window"])
            time.sleep(0.3)
        self.a.say(L2("Watch, I did it for you. Next time, you try!", "देखो, मैंने करके दिखाया। अगली बार तुम कोशिश करना!"))
        self.did = True

    # ---- watching the screen
    def _listing(self):
        if not getattr(self, "dir", None) or not self.dir.is_dir():
            return set()
        return {p.name.lower() for p in self.dir.iterdir()}

    def _win_title(self, hwnd):
        return self.os.window_title(hwnd) if hwnd else ""

    def passed(self) -> bool:
        w = self.step["wait"]
        typ = w["type"]
        now = self.a.clock()
        if typ == "seconds":
            return now - self.t0 >= w.get("n", 3)
        if typ == "start_open":
            return self.os.start_open()
        if typ == "start_closed":
            return not self.os.start_open()
        if typ == "confirm":
            return self.did
        if typ == "confirm_or_app":
            return self.did or bool(self.os.find_app_window(self.slots.get("app_id")))
        if typ == "app_open":
            h = self.os.find_app_window(self.slots.get("app_id"))
            if h:
                self.target = h
            return bool(h)
        if typ == "foreground_changed":
            fg = self.os.foreground().get("hwnd")
            return bool(fg and fg != self.fg0)
        if typ == "folder_changed":
            return bool(self._listing() - self.listing0)
        if typ == "folder_named":
            cur = self._listing()
            new = cur - self.base_listing
            return bool(new) and not any(n.startswith("new folder") for n in new)
        if typ == "clipboard_changed":
            return self.os.clipboard_seq() != self.clip0
        if typ == "clipboard_image":
            return self.os.clipboard_seq() != self.clip0 and self.os.clipboard_has_image()
        if typ == "save_dialog":
            fg = self.os.foreground()
            return fg.get("cls") == "#32770" or any(x in fg.get("title", "").lower() for x in ("save", "सहेज"))
        if typ in ("title_dirty", "title_saved"):
            title = self._win_title(self.target) if self.target else ""
            if typ == "title_dirty":
                return self.did or "*" in title
            low = title.lower()
            return bool(title) and "*" not in title and "untitled" not in low and "शीर्षकहीन" not in title
        if typ.startswith("target_"):
            if not self.target:
                self.target = self.os.find_app_window(self.slots.get("app_id"))
            want = typ.split("_", 1)[1]
            state = self.os.window_state(self.target)
            if want == "restored":
                return state in ("normal", "maximized")
            return state == want
        return self.did

    def check_now(self, force_confirm=False):
        if self.passed():
            if self.step["wait"]["type"] != "seconds":
                self.a.say(L2("Good!", "बढ़िया!"))
            self.advance()
            return True
        if force_confirm:
            self.did = False
            self.a.say(L2("Not yet. Look at the glowing circle and try again.", "अभी नहीं हुआ। चमकते गोले को देखो और फिर कोशिश करो।"))
            self._point(self.step)
        return False

    def tick(self):
        if not self.active:
            return
        if self.target is None and self.g.get("setup", {}).get("open_app"):
            self.target = self.os.find_app_window(self.g["setup"]["open_app"])
        if self.check_now():
            return
        st = self.step
        wait = max(self.HINT_AFTER, st["wait"].get("seconds", 0))
        if self.a.clock() - self.t0 > wait * (self.hints + 1):
            self.hints += 1
            if self.hints >= 2 and st.get("do"):
                self.a.pending = ("do_step",)
                self.a.say(L2("Shall I do this step for you? Say: do it for me.", "क्या मैं यह करके दिखाऊँ? बोलो: तुम करो।"))
                self.a._ui({"mode": "guide", "title": self.fmt(self.g["title"]), "step": self.i + 1, "total": len(self.g["steps"]),
                            "text": self.fmt(st["say"]), "can_do": True, "offer_do": True,
                            "confirm": st["wait"]["type"].startswith("confirm")})
            else:
                self.a.say(self.fmt(st.get("hint") or st["say"]))
            self._point(st)
