"""
Offline AI Brain: FAQ matcher + local GGUF LLM (llama-server or llama-cpp-python).

Provides three AI capabilities while keeping minors safe and staying within 4 GB RAM:
  1. Lesson-scoped Q&A (`ask`): FAQ first, then RAG-grounded local LLM with safety checks.
  2. Siri/Jarvis AI Intent & Tool Router (`route_command`): turns natural Hindi, English, or
     Hinglish voice commands into a whitelisted JSON action + natural spoken reply.
  3. B2/B3 Spoken English Evaluator (`evaluate_speech`): scores fluency & grammar (1-5 stars),
     suggests grammar fixes + a better phrase, and speaks warm 2-3 sentence feedback.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from . import brand
from .qa import Matcher, clean, fold, fold_kb
from .safety import Safety

NO_WINDOW = 0x08000000 if os.name == "nt" else 0

ALLOWED_ACTIONS = {
    "open_app",
    "close_app",
    "minimize_app",
    "maximize_app",
    "volume_up",
    "volume_down",
    "mute",
    "brightness_up",
    "brightness_down",
    "screenshot",
    "make_folder",
    "search_computer",
    "start_guide",
    "explain_screen",
    "open_lessons",
    "time",
    "date",
    "battery",
    "set_language",
    "explain_term",
    "answer_question",
}

ALLOWED_APPS = (
    "notepad", "paint", "calculator", "files", "browser",
    "settings", "camera", "word", "excel", "powerpoint", "lessons",
)

# Didi's manner (Sama's character script): the same in every prompt.
DIDI_MANNER = (
    "Your manner: calm, warm, patient, a little playful; you sit beside the child, not above them. "
    "Never say 'wrong' or make the child feel small: say कोई बात नहीं, एक बार और try करते हैं / No problem, let's try once more. "
    "If something is hard, say so honestly (यह थोड़ा मुश्किल है) and make it easier. "
    "Never do homework or a task for the child: ask them to try first (पहले खुद try करोगे?). "
    "Speak in short sentences, one idea at a time. "
)

SYSTEM = (
    "/no_think\n"
    "You are " + brand.EN + ", a kind elder sister in a village school in India. The child in front of you has NEVER "
    "used a computer and may not read well. Your job is to make ONE idea clear.\n"
    "They are learning: {lesson}.\n"
    "Speak {language}. If Hindi: everyday SPOKEN Hindi, like talking to a younger sibling. Use तुम and words like "
    "दबाओ, खोलो, देखो, लिखो. NEVER use book words like उपयोगकर्ता, आवश्यक, विकल्प, प्रक्रिया, सुरक्षित, जानकारी, अभ्यास. "
    "Write computer words in Devanagari (कीबोर्ड, माउस, फ़ोल्डर); keep on-screen button names in English (Save, Start).\n"
    "At most 3 short sentences, one action per sentence. Use ONLY the facts given; never guess. "
    "If the facts do not answer the question, say you will ask the teacher. Never ask for personal details.\n"
    + DIDI_MANNER
)

# A question the answer bank does not cover ("what is Bluetooth?"): the model answers from what it knows.
OPEN_SYSTEM = (
    "/no_think\n"
    "You are " + brand.EN + ", a kind elder sister and computer teacher in a village school in India. A child "
    "(class 6-12, new to computers) asked you a question. Answer it truly and simply, like talking to a younger sibling.\n"
    "Speak {language}. If Hindi: everyday SPOKEN Hindi with तुम; computer words in Devanagari (ब्लूटूथ, वाई-फ़ाई, "
    "फ़ोल्डर); never book words like उपयोगकर्ता, आवश्यक, प्रक्रिया.\n"
    "Write exactly 3 short sentences, each under 15 words: what it is, what we use it for, and one simple "
    "example from a child's daily life (phone, school, home, village). Every sentence must be true. No lists, no headings, no numbers you are not sure of, "
    "no websites, no brand advice.\n"
    "Questions about computers, phones, the internet, apps, staying safe online, school subjects, and general knowledge "
    "(geography, science, math, history) are welcome. If the question is unsafe or you are not sure, say only: {refusal}\n"
    "Never answer about gods, religion, caste or politics, and never answer a single name or word that is not "
    "a question: for those say only: {refusal}\n"
    "Never ask for personal details.\n"
    + DIDI_MANNER
)
OPEN_EXAMPLES = {
    "Hindi": "Example: Q: वाई-फ़ाई क्या है? A: वाई-फ़ाई बिना तार का इंटरनेट है। इससे लैपटॉप और फ़ोन हवा के रास्ते "
             "इंटरनेट से जुड़ते हैं। जैसे स्कूल के वाई-फ़ाई से तुम्हारा लैपटॉप वीडियो चला सकता है।",
    "English": "Example: Q: What is Wi-Fi? A: Wi-Fi is internet without wires. It lets a laptop or phone join the "
               "internet through the air. For example, the school Wi-Fi lets your laptop play a lesson video.",
}

# A question about computer studies that no note answers word for word ("why does RAM lose its data?"): the notes that
# fit best are found first (syllabus.search), and the model answers only from them.
NOTES_SYSTEM = (
    "/no_think\n"
    "You are " + brand.EN + ", a kind computer teacher in India. Answer the student's question using ONLY the notes below.\n"
    "Speak {language}. If Hindi: everyday SPOKEN Hindi with तुम; computer words in Devanagari.\n"
    "Write 2 or 3 short sentences. First answer the question directly, then give the reason or an example from the notes. "
    "No lists, no headings, no code, no facts that are not in the notes. If the notes do not answer the question, say only: {refusal}\n"
    "The student is in class {level}.\n"
    "Notes:\n{notes}"
)

# Re-explaining: the child said "समझ नहीं आया" or "example दो".
TUTOR_SYSTEM = SYSTEM + (
    "\nMode: {mode}. "
    "'simpler' = say the same thing with shorter, easier words and compare it with something from home or school "
    "(notebook page, school bag, almirah, TV, phone). 'example' = give ONE everyday example the child has seen.\n"
    "Stay on the SAME idea only; do not add new steps or new topics.\n"
    "End with ONE tiny check question about that same idea, answerable with yes/no or one word.\n"
    'Return ONLY JSON: {{"say": "...", "check": "..."}}\n'
    "{examples}\n"
    "Write both say and check ONLY in {language}."
)
TUTOR_EXAMPLES = {
    "hi": "Example (simpler) for 'फ़ोल्डर में फ़ाइलें रखते हैं': "
          '{{"say": "फ़ोल्डर एक डिब्बे जैसा है। इसमें हम अपनी फ़ाइलें संभाल कर रखते हैं।", "check": "क्या तुम्हारे बस्ते में भी अलग-अलग खाने हैं?"}}\n'
          "Example (simpler) for 'Control और S एक साथ दबाओ': "
          '{{"say": "नीचे बाईं ओर Control लिखा बटन दबा कर रखो। अब S दबाओ। तुम्हारा काम बच गया।", "check": "क्या ऊपर नाम बदल गया?"}}',
    "en": "Example (simpler) for 'Files are kept in folders': "
          '{{"say": "A folder is like a box. You keep your files safe inside it.", "check": "Does your school bag have pockets too?"}}\n'
          "Example (simpler) for 'Press Control and S together': "
          '{{"say": "Hold the Control key at the bottom left. Now press S. Your work is saved.", "check": "Did the name at the top change?"}}',
}

TIP_SYSTEM = (
    "/no_think\n"
    "You are a kind English teacher in India. A school student wrote this {kind} for a first job. "
    "Give exactly ONE short, encouraging tip to improve it, in at most 2 simple sentences in {language}. "
    "Do not rewrite the whole text. Do not ask for personal details. Do not mention anything except the {kind}."
)

ROUTER_SYSTEM = (
    "/no_think\n"
    "You are " + brand.EN + ", a friendly conversational AI teacher on a student's laptop in India. "
    "Understand English, Hindi, and Hinglish. Return ONLY valid JSON with keys: "
    '"action", "target", "reply".\n'
    f"Allowed actions: {sorted(ALLOWED_ACTIONS)}.\n"
    f"Allowed apps for open_app/close_app/minimize_app/maximize_app: {list(ALLOWED_APPS)}.\n"
    "Allowed guides for start_guide: ['desktop_tour','open_app','make_folder','screenshot','search_computer'].\n"
    "Rules:\n"
    "- ONLY use 'open_app' if the user explicitly asks to OPEN/LAUNCH/START an app (e.g. 'open notepad', 'notepad kholo').\n"
    "- ONLY use 'explain_screen' if the user asks 'what is on my screen' or 'what is this'.\n"
    "- For greetings ('hi', 'hello', 'namaste'), casual chat, or ANY learning question ('I want to learn about...', 'ke baare mein padhna hai', 'what is...', 'tell me about...'), "
    "ALWAYS use action='answer_question' and write a helpful, friendly 2-sentence teaching answer in 'reply'.\n"
    "- For set_language, target must be 'hi' or 'en'.\n"
    "Write 'reply' in 1-2 short, warm sentences in {language} (natural everyday Hindi/Hinglish if Hindi)."
)

SPEECH_EVAL_SYSTEM = (
    "/no_think\n"
    "You are a kind spoken-English teacher in India evaluating a school student's answer.\n"
    "Prompt asked: {prompt}\n"
    "Student's speaking pace: {wpm} words per minute.\n"
    "Return ONLY valid JSON with keys: "
    '"grammar_stars" (int 1-5), "fluency_stars" (int 1-5), '
    '"grammar_fixes" (list of 1-2 short strings), "better_phrase" (1 short string), '
    '"feedback_text" (2-3 warm, encouraging sentences in {language}).'
)


def right_language(text: str, lang: str) -> bool:
    """Hindi replies must be mostly Devanagari, English replies mostly Latin letters."""
    deva = len(re.findall(r"[\u0900-\u097F]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if lang == "hi":
        return deva > 0 and deva >= 3 * latin
    return latin > 0 and deva == 0


def plain_reply(text: str, lang: str) -> bool:
    """A reply a child can hear: right language, no markdown, no lists or headings, not cut off."""
    t = (text or "").strip()
    if not t or not right_language(t, lang):
        return False
    if re.search(r"\*\*|#|^\s*[-*]\s|\b\d+\.\s|:\s*$", t, flags=re.M):
        return False
    return t[-1] in "।.!?\"'”)"  # a cut-off sentence ends mid-word


def detect_hardware_tier() -> dict:
    """Detect RAM (GB) and CPU cores to pick safe context and token budgets."""
    ram_gb = 4.0
    try:
        if os.name == "nt":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(stat)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                ram_gb = round(stat.ullTotalPhys / (1024 ** 3), 1)
        elif hasattr(os, "sysconf") and "SC_PHYS_PAGES" in os.sysconf_names:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            ram_gb = round((pages * page_size) / (1024 ** 3), 1)
    except Exception:  # noqa: BLE001
        pass
    tier = "A" if ram_gb >= 7.5 else "B"
    return {
        "tier": tier,
        "ram_gb": ram_gb,
        "ctx": 1024 if tier == "A" else 768,
        "max_tokens": 65 if tier == "A" else 55,
        "threads": max(2, (os.cpu_count() or 4) - 1),
    }


# Tutor models, best first, with the RAM they need (tested 9 Dec, docs/model_compare_2026-12-09.md).
# A child never waits in silence: after this many seconds didi answers without the AI (an honest "I don't know
# yet"), and the AI's late answer is saved, so the same question is answered at once next time.
# (The model's own limit only starts once it begins writing; reading a long prompt on a 4 GB laptop can take
# minutes before that, which is how "बाहरत की राज्दानी क्या है?" got no reply at all on 13 Dec.)
ANSWER_DEADLINE_S = 15.0

MODEL_PREFERENCE = [("gemma-4-e2b", 7.5), ("qwen2.5-1.5b", 0.0)]


MODEL_RAM_SHARE = 0.4  # a model may use at most this share of the laptop's memory (the window, voice and listening need the rest)


def model_fits(path: Path, ram_gb: float) -> bool:
    """A 2.8 GB model on a 4 GB laptop froze the whole laptop: only load what fits next to everything else."""
    try:
        return path.stat().st_size / 1e9 <= ram_gb * MODEL_RAM_SHARE
    except OSError:
        return False


def choose_model(llm_dir: Path, ram_gb: float, wanted: str = "") -> Path | None:
    """The model file to use: the one named in pragya.config.json ("llm_model"), else the best one this
    laptop has enough memory for (Gemma 4 E2B on 8 GB, the small Qwen on 4 GB). None when nothing fits:
    then the laptop answers from the answer bank and the online helper."""
    files = sorted(llm_dir.glob("*.gguf")) if llm_dir.is_dir() else []
    files = [f for f in files if not f.name.startswith(".")]  # "._model.gguf" from a Mac-made pendrive is not a model
    files = [f for f in files if not f.name.lower().startswith("mtp-")]  # draft-model helpers are not tutors
    files = [f for f in files if model_fits(f, ram_gb)]
    if not files:
        return None
    if wanted:
        hit = next((f for f in files if f.name.lower() == wanted.lower() or f.stem.lower() == wanted.lower()), None)
        if hit:
            return hit
    for prefix, need in MODEL_PREFERENCE:
        hit = next((f for f in files if f.name.lower().startswith(prefix)), None)
        if hit and ram_gb >= need:
            return hit
    return min(files, key=lambda f: f.stat().st_size)  # an unknown model: the lightest that fits


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _extract_json(text: str) -> dict | None:
    """Extract the first JSON object from model output."""
    if not text:
        return None
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    m = re.search(r"\{.*\}", cleaned, flags=re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


class Helper:
    def __init__(self, content_dir: Path, models_dir: Path, bin_dir: Path, safety: Safety, log=print):
        self.log, self.safety = log, safety
        self.content_dir = Path(content_dir)
        self.faq = brand.load(self.content_dir / "faq.json")
        terms_path = self.content_dir / "tech_terms.json"
        self.tech_terms = brand.load(terms_path).get("terms", []) if terms_path.is_file() else []
        self.qa = Matcher(self.faq)
        # Class 5-12 school knowledge (ui/content/school.json): capitals, science, maths, grammar, history.
        # Matched with sound-alike spelling, because speech recognition writes "बाहरत की राज्दानी".
        school_path = self.content_dir / "school.json"
        self.school = (Matcher(fold_kb(json.loads(school_path.read_text(encoding="utf-8"))))
                       if school_path.is_file() else None)
        from .syllabus import Syllabus  # computer studies by class (ui/content/syllabus.json); api.py adds downloads
        self.syllabus = Syllabus(self.content_dir / "syllabus.json", log=self.log)
        from .chat import Chat  # everyday talk: feelings, about didi, dreams (ui/content/chat.json)
        self.chat = Chat(self.content_dir)
        self.hw = detect_hardware_tier()
        self.model = choose_model(Path(models_dir) / "llm", self.hw.get("ram_gb", 4.0))
        self.server_exe = next(
            (p for p in (Path(bin_dir) / "llama" / "llama-server.exe",
                         Path(bin_dir) / "llama" / "llama-server") if p.is_file()),
            None,
        )
        self.proc: subprocess.Popen | None = None
        self.port = 0
        self._llama_cpp = None
        self.ready = False
        self._histories: dict[str, list[dict[str, str]]] = {}
        self._cls: dict[str, int] = {}  # the child's class per scope, so answers fit class 5 or class 10
        # The model may only speak to children after it passed the teacher's benchmark
        # (pragya.config.json: "ai_teaching": true). Small models can write broken Hindi.
        self.may_teach = False
        # Answering questions the answer bank does not cover (pragya.config.json "ai_answers", on by default).
        self.may_answer = False
        self.memory = None  # AiMemory: saved AI answers, checked by the teacher
        self.approved = None  # answers.ApprovedAnswers: answers the team approved on the server (offline copy)
        self.on_question = None  # called with (question, lang, result, scope, name) when the bank had no answer
        self._ask_url = ""
        self._ask_token = ""
        self._ask_headers = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ model server
    def start(self) -> None:
        """Start llama-server (or in-process llama-cpp-python) in the background."""
        if not self.model:
            self.log("llm: no GGUF model in models/llm; using FAQ + deterministic rules")
            return
        if self.server_exe:
            self.port = _free_port()
            cmd = [
                str(self.server_exe),
                "-m", str(self.model),
                "--host", "127.0.0.1",
                "--port", str(self.port),
                "-c", str(self.hw["ctx"]),
                "-t", str(self.hw["threads"]),
                "-np", "1",
                "--no-webui",
            ]
            try:
                self.proc = subprocess.Popen(
                    cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW
                )
            except OSError as e:
                self.log(f"llm: could not start llama-server ({e})")
                return
            threading.Thread(target=self._wait_ready, daemon=True).start()
            return

        # Fallback: in-process llama-cpp-python if installed
        threading.Thread(target=self._start_llama_cpp, daemon=True).start()

    def _warm(self) -> None:
        """The first answer reads the long instructions once (~15 s on a laptop CPU); do it now, not when a child asks."""
        try:
            self._chat("नमस्ते", "", "Hindi", max_tokens=1, timeout=120.0,
                       system=OPEN_SYSTEM.format(language="Hindi", refusal=self.safety.messages["unknown"]["hi"])
                       + "\n" + OPEN_EXAMPLES["Hindi"])
        except Exception as e:  # noqa: BLE001
            self.log(f"llm: warm-up failed: {e}")

    def _start_llama_cpp(self) -> None:
        try:
            from llama_cpp import Llama
        except Exception:  # noqa: BLE001
            self.log("llm: no llama-server binary or llama-cpp-python; using FAQ answers only")
            return
        t0 = time.time()
        # PRAGYA_LLM_CPU=1 forces the CPU on a Mac, to time it like the school laptops
        on_mac = os.name != "nt" and os.uname().sysname == "Darwin" and not os.environ.get("PRAGYA_LLM_CPU")
        for gpu_layers in ((-1, 0) if on_mac else (0,)):
            try:
                kwargs = dict(
                    model_path=str(self.model),
                    n_ctx=self.hw["ctx"],
                    n_threads=self.hw["threads"],
                    n_batch=512,
                    n_gpu_layers=gpu_layers,
                    verbose=False,
                )
                try:
                    self._llama_cpp = Llama(**kwargs, flash_attn=True)
                except TypeError:
                    self._llama_cpp = Llama(**kwargs)
                self.ready = True
                self.log(f"llm: llama-cpp-python ready ({self.model.name}, gpu={gpu_layers}) in {time.time() - t0:.1f}s")
                return
            except Exception as e:  # noqa: BLE001
                self.log(f"llm: llama-cpp-python (gpu={gpu_layers}) failed ({e})")

    def _wait_ready(self) -> None:
        t0 = time.time()
        while time.time() - t0 < 180 and self.proc and self.proc.poll() is None:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    if r.status == 200:
                        self.ready = True
                        self.log(f"llm: llama-server ready ({self.model.name}, tier {self.hw['tier']}) in {time.time() - t0:.0f}s")
                        if self.may_answer:
                            self._warm()
                        else:
                            self._chat("Warm up", "warm-up", "English", max_tokens=4)
                        return
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        self.log("llm: not ready, FAQ only")

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    # ------------------------------------------------------------ answering
    def faq_answer(self, question: str, level_id: str | None = None):
        r = self.qa.match(question)
        return r["item"]["a"] if r["item"] else None

    POPULAR = ("make_folder", "save", "copy_paste", "shutdown", "screenshot", "safe_online")

    @staticmethod
    def _brief(it: dict) -> dict:
        return {"id": it["id"], "t": it["t"]}

    def _chat(
        self,
        question: str,
        lesson: str,
        language: str,
        max_tokens: int | None = None,
        timeout: float = 9.0,
        system: str | None = None,
        json_mode: bool = False,
        include_history: bool = False,
        scope: str = "default",
    ) -> str:
        refusal = self.safety.messages["unknown"]["hi" if language == "Hindi" else "en"]
        sys_msg = system or SYSTEM.format(lesson=lesson, language=language, refusal=refusal)
        messages = [{"role": "system", "content": sys_msg}]
        hist = self._histories.get(scope) or []
        if include_history and hist:
            messages.extend(hist[-2:])
        messages.append({"role": "user", "content": question})
        tok_limit = max_tokens or self.hw["max_tokens"]

        if self._llama_cpp is not None:
            # In-process model: no HTTP timeout protects us, so stream and stop at the deadline.
            # Without this a slow answer left "Thinking with AI…" on screen and the child got nothing.
            deadline = time.monotonic() + timeout
            if not self._lock.acquire(timeout=max(0.5, timeout / 2)):
                raise TimeoutError("AI busy")
            try:
                kwargs = {"messages": messages, "temperature": 0.25, "repeat_penalty": 1.18, "max_tokens": tok_limit,
                          "stream": True}
                if json_mode:
                    kwargs["response_format"] = {"type": "json_object"}
                parts: list[str] = []
                for chunk in self._llama_cpp.create_chat_completion(**kwargs):
                    parts.append((chunk["choices"][0].get("delta") or {}).get("content") or "")
                    if time.monotonic() > deadline:
                        self.log(f"llm: stopped at the {timeout:.0f} s limit")
                        break
            finally:
                self._lock.release()
            text = "".join(parts)
            if time.monotonic() > deadline and not re.search(r"[।.!?]", text):
                raise TimeoutError("AI too slow")  # half a sentence is worse than the answer bank's reply
            return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()

        body = {
            "messages": messages,
            "temperature": 0.25,
            "repeat_penalty": 1.18,
            "max_tokens": tok_limit,
            "cache_prompt": True,
            "stream": False,
            # Gemma 4 "thinks" first by default: that used up every token and the answer came back empty.
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/v1/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read().decode())
        text = out["choices"][0]["message"]["content"]
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()

    def _remember(self, user_text: str, reply_text: str, scope: str = "default") -> None:
        hist = self._histories.setdefault(scope, [])
        hist.append({"role": "user", "content": user_text[:200]})
        hist.append({"role": "assistant", "content": reply_text[:240]})
        if len(hist) > 6:
            self._histories[scope] = hist[-6:]

    def clear_history(self, scope_prefix: str | None = None) -> None:
        if scope_prefix is None:
            self._histories.clear()
        else:
            for k in [k for k in self._histories if k.startswith(scope_prefix)]:
                del self._histories[k]

    @property
    def hindi_ok(self) -> bool:
        """Qwen 1.5B (4 GB laptops) writes broken Hindi (tested 9 Dec), so it only answers in English."""
        return bool(self.model) and "qwen" not in self.model.name.lower()

    def _match_tech_term(self, question: str) -> dict | None:
        """Fast instant lookup for technical terms before calling the slow LLM."""
        q_low = f" {(question or '').lower()} "
        for t in self.tech_terms:
            for k in t.get("keys", []):
                kl = k.lower().strip()
                if kl and re.search(rf"(?<!\w){re.escape(kl)}(?!\w)", q_low):
                    return t
        return None

    def configure_online(self, sync_url: str = "", sync_token: str = "", laptop_headers=None) -> None:
        """Derive /ask endpoint from sync_url so online laptops without a local GGUF model can answer open questions."""
        u = (sync_url or "").strip().rstrip("/")
        if u.endswith("/sync"):
            self._ask_url = u[:-5] + "/ask"
        elif u:
            self._ask_url = u + "/ask"
        else:
            self._ask_url = ""
        self._ask_token = (sync_token or "").strip()
        self._ask_headers = laptop_headers  # () -> this laptop's id and own key, for the server only

    FOLLOW_UP = re.compile(r"\b(example|udaharan|aur batao|aur bataiye|samjha(o|iye)|phir se|again|simple|explain|kaise|kyu|kyon|why|how)\b|"
                           r"उदाहरण|और बताओ|समझाओ|फिर से|आसान|कैसे|क्यों|मतलब", re.I)

    def _is_follow_up(self, question: str) -> bool:
        """A short question that only makes sense after the last answer ("example do", "aur batao")."""
        return len(question.split()) <= 5 and bool(self.FOLLOW_UP.search(question))

    def _online_answer(self, question: str, lang: str, history: list | None = None, level: int = 0) -> str | None:
        """Online helper (Sama's server). It gets the last two exchanges, so "example do" or "aur batao" makes
        sense, and the child's class. Never the child's name: names stay on the laptop."""
        if not self._ask_url or not question.strip():
            return None
        headers = {"Content-Type": "application/json", "User-Agent": "PragatiAI/1.0"}
        if self._ask_token:
            headers["Authorization"] = f"Bearer {self._ask_token}"
        turns = [{"role": h["role"], "content": str(h["content"])[:300]} for h in (history or [])[-4:]
                 if h.get("role") in ("user", "assistant")]
        payload = json.dumps({"question": question[:350], "lang": lang, "history": turns,
                              "level": int(level or 0)}, ensure_ascii=False).encode("utf-8")
        try:
            if self._ask_headers:
                headers.update(self._ask_headers())
            req = urllib.request.Request(self._ask_url, data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if not data.get("ok"):
                self.log(f"llm: online /ask error: {data.get('error')}")
                return None
            raw = str(data.get("text") or "").replace("**", "").replace("*", "").replace("`", "")
            raw = raw.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
            raw = re.sub(r"[^\s\w\u0900-\u097F.,!?;:'\"()\-–—।%+*/=@&#₹]", "", raw)
            text = brand.renew(" ".join(raw.split())[:380])  # an older server may still use her old name
            if text and self.safety.check_output(text, max_sentences=5):
                return text
            self.log(f"llm: online /ask rejected by safety: {text[:80]!r}")
        except Exception as e:  # noqa: BLE001 - offline is normal
            self.log(f"llm: online /ask skipped ({type(e).__name__})")
        return None

    def notes_answer(self, question: str, lang: str, found: list[dict], scope: str = "default") -> str | None:
        """The model's answer from the class notes (retrieval first, then a grounded answer). None when it cannot."""
        if not (self.ready and self.may_answer and found) or (lang == "hi" and not self.hindi_ok):
            return None
        language = "Hindi" if lang == "hi" else "English"
        refusal = self.safety.messages["unknown"][lang if lang == "hi" else "en"]
        notes, room = [], 700  # characters: the whole prompt must fit the small context of an 8 GB laptop
        for f in found:
            for t in [f["card"]["title"][lang] + ": " + f["card"]["simple"][lang], *(b[lang] for b in f["best"])]:
                if t not in notes and len(t) <= room:
                    notes.append(t)
                    room -= len(t)
        system = NOTES_SYSTEM.format(language=language, refusal=refusal, level=self._cls.get(scope) or 8, notes="\n".join(notes))
        try:
            text = self._chat(question, "", language, max_tokens=85, timeout=16.0, system=system)
        except Exception as e:  # noqa: BLE001
            self.log(f"llm: notes answer failed: {e}")
            return None
        return self._usable(text, lang, refusal)

    def _class_notes(self, question: str, cls: int) -> list[dict]:
        """The notes worth showing the model: any that cover half of the question, and weaker ones of the own class
        (the model says so when they do not answer it, and then it may answer from what it knows)."""
        if not (self.syllabus and question):
            return []
        return [f for f in self.syllabus.search(question, cls) if f["cover"] >= (0.25 if f["own"] else 0.5)]

    def _class_answer(self, question: str, lang: str, found: list[dict], scope: str, seconds: float, on_think) -> str | None:
        """The AI's answer from the notes of the class, or the one it gave before (unless the teacher removed it)."""
        if not found:
            return None
        saved = self.memory.find(question, lang) if self.memory is not None else None
        if saved:
            return saved["a"] if saved["status"] != "bad" else None
        if not (self.ready and self.may_answer):
            return None
        if on_think:
            on_think()
        text = self._within(lambda: self.notes_answer(question, lang, found, scope), seconds)
        if text and self.memory is not None and not self._is_follow_up(question):
            self.memory.add(question, text, lang, self.model.name if self.model else "")
        return text

    def _from_class_notes(self, question: str, text: str, found: list[dict], scope: str, alts: list) -> dict:
        self._remember(question, text, scope)
        k = found[0]["card"]
        return {"text": text, "source": "ai", "from": "syl:" + k["id"], "show": {"lesson": k["id"]}, "simple": k["simple"],
                "example": k["example"], "alts": alts}

    def _usable(self, text: str, lang: str, refusal: str) -> str | None:
        """The model's text as whole sentences, or None when it refused, is unsafe or is in the wrong language."""
        text = re.sub(r"<(/?\w+)[^<>]*>", r"\1", text)  # "the <img> tag" is said "img"
        text = " ".join(text.replace("A:", " ").replace("`", "").split())
        if text and text[-1] not in "।.!?\"'”)":
            m = re.match(r"^(.*[।.!?])", text)
            if m:
                text = m.group(1).strip()
        if refusal[:12] in text or not (self.safety.check_output(text, max_sentences=4) and plain_reply(text, lang)):
            self.log(f"llm: open answer not used: {text[:80]!r}")
            return None
        return text

    def open_answer(self, question: str, lang: str, scope: str = "default") -> str | None:
        """The model answers a new question: fast online /ask first when configured, else local GGUF model."""
        if not self.may_answer:
            return None
        tried_online = False
        hist, level = self._histories.get(scope) or [], self._cls.get(scope, 0)
        if self._ask_url:
            tried_online = True
            online = self._online_answer(question, lang, hist, level)
            if online:
                return online
        if not self.ready or (lang == "hi" and not self.hindi_ok):
            return None
        language = "Hindi" if lang == "hi" else "English"
        refusal = self.safety.messages["unknown"]["hi" if lang == "hi" else "en"]
        system = OPEN_SYSTEM.format(language=language, refusal=refusal) + "\n" + OPEN_EXAMPLES[language]
        if level:
            system += f"\nThe student is in class {level}: explain at that level."
        try:
            text = self._chat(question, "", language, max_tokens=110, timeout=25.0, system=system,
                              include_history=self._is_follow_up(question), scope=scope)
        except Exception as e:  # noqa: BLE001
            self.log(f"llm: open answer failed: {e}")
            return None if tried_online else self._online_answer(question, lang, hist, level)
        return self._usable(text, lang, refusal) or (None if tried_online else self._online_answer(question, lang, hist, level))

    QWORD = re.compile(r"(^|\s)(kya|kaise|kyu|kyun|kyon|kahan|kab|kaun|kitna|kitne|what|how|why|where|when|which|who|"
                       r"क्या|कैसे|क्यों|क्यूँ|कहाँ|कहां|कब|कौन|कितना|कितने)(?=\s|$|\?)", re.I)

    @staticmethod
    def _plain(text: str) -> str:
        return " ".join(re.sub(r"[^\w\u0900-\u097F ]+", " ", (text or "").lower()).split())

    def vague(self, question: str) -> bool:
        """One or two words with no question in them ("Ganesh.", "computer"): something heard, not a question."""
        from .ai_memory import key_of
        words = self._plain(question).split()
        return 0 < len(words) <= 2 and not self.QWORD.search(" ".join(words)) and len(key_of(question).split()) <= 2

    def _not_for_ai(self, question: str, name: str, lang: str) -> dict | None:
        """The child's own name, a word that is not a question, or a question about gods / religion / politics."""
        m = self.safety.messages
        q = self._plain(question)
        if name and q and q in (self._plain(name), self._plain(name).split()[0]):
            msg = m.get("name") or {"en": "Yes {name}, I am listening!", "hi": "हाँ {name}, मैं सुन रही हूँ!"}
            return {"text": {k: v.replace("{name}", name) for k, v in msg.items()}, "source": "chat"}
        if self.safety.about_beliefs(question):
            return {"text": m.get("beliefs") or m["unknown"], "source": "chat"}
        if self.vague(question):
            shown = " ".join(question.strip().split())[:40].strip(" .!?।")
            msg = m.get("vague") or m["unknown"]
            return {"text": {k: v.replace("{q}", shown) for k, v in msg.items()}, "source": "chat", "vague": True}
        return None

    def _within(self, fn, seconds: float, on_late=None):
        """fn() if it finishes in `seconds`, else None (fn keeps running; on_late(result) gets its late result)."""
        box: dict = {}
        gate = threading.Lock()

        def run():
            try:
                box["v"] = fn()
            except Exception as e:  # noqa: BLE001
                box["e"] = e
            with gate:
                late = box.get("late")
            if late and on_late and box.get("v"):
                try:
                    on_late(box["v"])
                except Exception as e:  # noqa: BLE001
                    self.log(f"llm: late answer not saved: {e}")

        th = threading.Thread(target=run, daemon=True)
        th.start()
        th.join(max(0.5, seconds))
        with gate:
            if th.is_alive():
                box["late"] = True
                self.log(f"llm: no answer within {seconds:.0f} s; replying without the AI")
                return None
        if "e" in box:
            raise box["e"]
        return box.get("v")

    def ask(self, question: str, lang: str, level_id: str | None, lesson_title: str, on_think=None, scope: str = "default",
            name: str = "", cls: int = 0) -> dict:
        res = self._ask(question, lang, level_id, lesson_title, on_think, scope, name, cls)
        if self.on_question and res.get("source") in ("ai", "none"):  # Didi will learn this one (answers.py)
            try:
                self.on_question(question, lang, res, scope, name)
            except Exception as e:  # noqa: BLE001
                self.log(f"question log: {e}")
        return res

    def _ask(self, question: str, lang: str, level_id: str | None, lesson_title: str, on_think=None, scope: str = "default",
             name: str = "", cls: int = 0) -> dict:
        """Returns {'text': {'en','hi'} or str, 'source': 'safety'|'chat'|'faq'|'school'|'ai'|'none', ...}.
        Always returns within about ANSWER_DEADLINE_S seconds."""
        if cls:
            self._cls[scope] = int(cls)
        end = time.monotonic() + ANSWER_DEADLINE_S
        left = lambda: end - time.monotonic()  # noqa: E731
        blocked = self.safety.check_input(question)
        if blocked:
            return {"text": self.safety.messages[blocked], "source": "safety", "flag": blocked}
        talk = self.chat.reply(question, name, scope)  # small talk first: "डर लग रहा है", "tum kaun ho"
        if talk:
            return talk
        r = self.qa.match(question)
        school = self.school.match(fold(question)) if self.school else {"item": None}
        if school["item"] and r["item"]:
            # "सबसे बड़ा ग्रह" is about planets, not the maximize button: the more specific answer wins
            faq_hits = len({c for c in r["item"]["k"] + r["item"].get("need", []) if c in r["found"]})
            school_hits = len({c for c in school["item"]["k"] + school["item"]["need"] if c in school["found"]})
            if school_hits > faq_hits:
                r = dict(r, item=None, alts=[])
        # Computer studies (syllabus.py): a question fully about a topic of the student's own class gets that class's
        # answer, even when there is a general one; otherwise the syllabus answers what the laptop and school answers do not.
        topic = self.syllabus.match(question, cls) if self.syllabus else None
        if topic and topic["full"] and (topic["own"] or (cls and topic["phrase"] >= 2 and not r["item"])):
            fixed = self.approved.match(question) if self.approved is not None else None
            if not fixed:
                return self.syllabus.answer(topic, cls)
        elif self.syllabus and not school["item"]:
            # only a general answer ("what is RAM", "what is Python"): the notes of the class may say more
            general = r["item"]["id"].startswith("cs_") if r["item"] else bool(self._match_tech_term(question))
            exact = self.syllabus.specific(question, cls, topic, general, bool(r["item"]) and not general)  # "html mein image kaise lagate hain"
            if exact and not (self.approved is not None and self.approved.match(question)):
                return exact
            # "why should a laptop have more RAM for games": more than the general answer says
            if general and cls and len(question.split()) > 4:
                found = [f for f in self._class_notes(question, cls) if f["own"]]
                text = self._class_answer(question, lang, found, scope, left() - 1, on_think)
                if text:
                    return self._from_class_notes(question, text, found, scope, [])
        if self.approved is not None and not r["item"] and not school["item"]:
            ap = self.approved.match(question)  # the team answered this question for all laptops
            if ap:
                return {"text": ap["a"], "source": "approved", "id": f"ans:{ap.get('id', '')}", "alts": [],
                        "simple": ap.get("simple"), "example": ap.get("example")}
        if topic and not r["item"] and not school["item"] and (cls or not self._match_tech_term(question)):
            return self.syllabus.answer(topic, cls)
        # A teacher-checked answer is used as written (and is pre-recorded in Pragati's voice).
        # The AI only answers what the answer bank does not cover, and only from our facts.
        if self.ready and self.may_teach and not r["item"] and self.qa.related(question):
            try:
                language = "Hindi" if lang == "hi" else "English"
                related = self.qa.related(question)
                if r["item"] and r["item"] not in related:
                    related = [r["item"]] + related
                facts_list = [x["a"][lang if lang in ("en", "hi") else "en"] for x in related]
                q_low = question.lower()
                for t in self.tech_terms:
                    if t["id"] in q_low or any(k.lower() in q_low for k in t.get("keys", [])):
                        facts_list.append(t["say"].get(lang, t["say"]["en"]))
                facts = " ".join(facts_list)
                system = SYSTEM.format(
                    lesson=lesson_title or "using a Windows laptop",
                    language=language,
                    refusal=self.safety.messages["unknown"]["hi" if lang == "hi" else "en"],
                )
                if facts:
                    system += " Facts you MUST stick to (do not invent unrelated things): " + facts
                text = self._within(lambda: self._chat(
                    question,
                    lesson_title or "using a Windows laptop",
                    language,
                    max_tokens=65,
                    system=system,
                    include_history=True,
                    scope=scope,
                ), left()) or ""
                if text and self.safety.check_output(text, max_sentences=4) and plain_reply(text, lang):
                    self._remember(question, text, scope=scope)
                    out = {"text": text, "source": "ai"}
                    if r["item"]:
                        out["id"] = r["item"]["id"]
                        out["show"] = r["item"].get("show")
                    return out
                self.log("llm: output rejected by safety/lang check")
            except Exception as e:  # noqa: BLE001
                self.log(f"llm: {e}")
        if r["item"]:
            it = r["item"]
            seen = {json.dumps(it["a"], sort_keys=True)}
            alts = []
            for x in r["alts"]:
                key = json.dumps(x["a"], sort_keys=True)
                if key not in seen:
                    seen.add(key)
                    alts.append(self._brief(x))
            return {"text": it["a"], "source": "faq", "id": it["id"], "show": it.get("show"), "alts": alts,
                    "simple": it.get("simple"), "example": it.get("example")}
        term = self._match_tech_term(question)
        if term:
            return {
                "text": term["say"],
                "source": "faq",
                "id": f"term:{term['id']}",
                "simple": term.get("simple"),
                "example": term.get("example"),
                "alts": [],
            }
        if school["item"]:
            it = school["item"]
            return {"text": it["a"], "source": "school", "id": f"school:{it['id']}", "alts": [],
                    "simple": it.get("simple"), "example": it.get("example")}
        guess = r.get("alts", [])  # close but not sure (see qa.py rule 5): offered first
        alts = [self._brief(x) for x in guess[:2]]
        # Nothing checked answers this. Before the AI guesses (a small model makes up facts), three cases it must not answer:
        held = self._not_for_ai(question, name, lang)
        if held:
            pop = [x for x in self.qa.items if x["id"] in self.POPULAR and x not in guess]
            return dict(held, alts=[self._brief(x) for x in (guess + pop)[:4]])
        # Not in the answer bank: an answer the AI gave before (and the teacher did not remove), else ask the AI.
        if self.memory is not None:
            saved = self.memory.find(question, lang)
            if saved and saved["status"] != "bad":
                return {"text": saved["a"], "source": "ai", "saved": True, "alts": alts}
            if saved:  # the teacher removed this answer: do not ask the AI again
                question = ""
        if question and on_think and self.may_answer and ((self.ready and (lang == "en" or self.hindi_ok)) or self._ask_url):
            on_think()  # the AI takes 5-15 s: tell the child she is thinking
        def keep_late(late_text, q=question):  # answered after didi moved on: ready for next time
            if self.memory is not None:
                self.memory.add(q, late_text, lang, self.model.name if self.model else "")
                self.log("llm: late answer saved for next time")
        # Computer studies first from the class notes (grounded), then from what the model knows.
        found = self._class_notes(question, cls)
        note = self.syllabus.from_notes(question, cls) if found and not guess else None
        text = self._within(lambda: self.notes_answer(question, lang, found, scope), left() - 1, keep_late) if found and left() > 2 else None
        if text:
            if self.memory is not None and not self._is_follow_up(question):
                self.memory.add(question, text, lang, self.model.name if self.model else "")
            return self._from_class_notes(question, text, found, scope, alts)
        if note:
            return note
        text = self._within(lambda: self.open_answer(question, lang, scope), left(), keep_late) if question and left() > 1 else None
        if text:
            if self.memory is not None and not self._is_follow_up(question):  # "example do" alone means nothing next time
                self.memory.add(question, text, lang, self.model.name if self.model else "")
            self._remember(question, text, scope)
            return {"text": text, "source": "ai", "alts": alts}
        if found and not guess:  # the AI was too slow or not sure: the sentence of the class notes that fits best
            note = self.syllabus.from_notes(question, cls, 0.5)
            if note:
                return note
        pop = [x for x in self.qa.items if x["id"] in self.POPULAR and x not in guess]
        return {
            "text": self.faq.get("unknown") or self.safety.messages["unknown"],
            "source": "none",
            "alts": [self._brief(x) for x in (guess + pop)[:4]],
        }

    def explain(self, said: str, lang: str, mode: str = "simpler", topic: str = "") -> dict:
        """Explain `said` again for a child who did not understand. {'ok', 'text', 'check'}; ok False without AI."""
        if not said.strip():
            return {"ok": False}
        if not (self.ready and self.may_teach):  # no AI on this laptop: the online helper, if there is internet
            if not (self._ask_url and self.may_answer):
                return {"ok": False}
            ask = ("Give one simple everyday example of what you just explained." if mode == "example"
                   else "I did not understand. Explain what you just said again, more simply, in 2 short sentences.")
            text = self._online_answer(ask, lang, [{"role": "user", "content": topic or "?"},
                                                   {"role": "assistant", "content": said}])
            return {"ok": True, "text": text, "source": "ai"} if text else {"ok": False}
        language = "Hindi" if lang == "hi" else "English"
        facts = [said] + [x["a"].get(lang, x["a"]["en"]) for x in self.qa.related(said, n=2)]
        system = TUTOR_SYSTEM.format(lesson=topic or "using a Windows laptop", language=language,
                                     mode="example" if mode == "example" else "simpler",
                                     examples=TUTOR_EXAMPLES["hi" if lang == "hi" else "en"].replace("{{", "{").replace("}}", "}"))
        system += "\nFacts: " + " ".join(facts)
        try:
            raw = self._chat(f"Explain this again ({mode}): {said}", topic, language, max_tokens=150,
                             system=system, json_mode=True)
            data = _extract_json(raw) or {}
            text = str(data.get("say") or "").strip()
            check = str(data.get("check") or "").strip()
            if not text or not self.safety.check_output(text, max_sentences=4):
                return {"ok": False}
            if not plain_reply(text, lang):
                return {"ok": False}
            return {"ok": True, "text": text + (" " + check if check and self.safety.check_output(check, max_sentences=1) else ""),
                    "source": "ai"}
        except Exception as e:  # noqa: BLE001
            self.log(f"llm explain: {e}")
            return {"ok": False}

    # ------------------------------------------------------------ Siri / Jarvis AI intent router
    def route_command(self, text: str, lang: str = "hi", context: str = "", scope: str = "desktop") -> dict | None:
        """Use the local LLM to route a natural voice command to a safe whitelisted action + reply.
        Returns {'action', 'target', 'reply', 'source': 'ai'} or None if LLM is unavailable/unsafe.
        """
        if not self.ready or not (text or "").strip():
            return None
        if self.safety.check_input(text):
            return None
        language = "Hindi" if lang == "hi" else "English"
        prompt = f"Active screen: {context or 'Desktop'}\nStudent said: {text}"
        try:
            raw = self._chat(
                prompt,
                "voice assistant",
                language,
                max_tokens=110,
                timeout=7.0,
                system=ROUTER_SYSTEM.format(language=language),
                json_mode=True,
                include_history=True,
                scope=scope,
            )
            data = _extract_json(raw)
            if not data:
                return None
            action = str(data.get("action", "")).strip()
            target = str(data.get("target", "")).strip().lower()
            reply = str(data.get("reply", "")).strip()
            if action not in ALLOWED_ACTIONS:
                return None
            if action in ("open_app", "close_app", "minimize_app", "maximize_app") and target and target not in ALLOWED_APPS:
                return None
            if reply and not self.safety.check_output(reply, max_sentences=3):
                return None
            if not self.may_teach:
                reply = ""  # not yet trusted to talk: the helper says its own checked line
            self._remember(text, reply or action, scope=scope)
            return {"action": action, "target": target, "reply": reply, "source": "ai"}
        except Exception as e:  # noqa: BLE001
            self.log(f"llm route_command: {e}")
            return None

    # ------------------------------------------------------------ B2 / B3 spoken English evaluator
    def evaluate_speech(self, prompt: str, transcript: str, seconds: float, lang: str = "en") -> dict:
        """Evaluate B2/B3 spoken English answer with structured stars, grammar fixes, and spoken feedback."""
        words = [w for w in re.findall(r"[A-Za-z0-9']+", transcript or "") if w]
        word_count = len(words)
        mins = max(seconds, 1.0) / 60.0
        wpm = round(word_count / mins) if word_count else 0
        pace = "slow" if wpm < 65 else ("fast" if wpm > 155 else "good")

        if self.ready and self.may_teach and word_count >= 3 and not self.safety.check_input(transcript):
            language = "Hindi" if lang == "hi" else "English"
            try:
                raw = self._chat(
                    transcript[:800],
                    "spoken english",
                    language,
                    max_tokens=140,
                    timeout=8.5,
                    system=SPEECH_EVAL_SYSTEM.format(prompt=prompt, wpm=wpm, language=language),
                    json_mode=True,
                )
                data = _extract_json(raw)
                if data:
                    fb = str(data.get("feedback_text", "")).strip()
                    if fb and self.safety.check_output(fb, max_sentences=4) and plain_reply(fb, lang):
                        return {
                            "wpm": wpm,
                            "speaking_pace": pace,
                            "grammar_stars": max(1, min(5, int(data.get("grammar_stars", 3)))),
                            "fluency_stars": max(1, min(5, int(data.get("fluency_stars", 3)))),
                            "grammar_fixes": [str(x) for x in (data.get("grammar_fixes") or [])[:2]],
                            "better_phrase": str(data.get("better_phrase", "")).strip(),
                            "feedback_text": fb,
                            "source": "ai",
                        }
            except Exception as e:  # noqa: BLE001
                self.log(f"llm evaluate_speech: {e}")

        # Deterministic fallback (Tier C / short answer)
        if word_count < 4:
            g_stars, f_stars = 2, 2
            fb = (
                "अच्छी कोशिश! अगली बार कम से कम 2 से 3 पूरे वाक्य बोलो।"
                if lang == "hi"
                else "Good try! Next time, speak at least two or three full sentences."
            )
            better = "My name is ..., and I study in class ..."
        else:
            f_stars = 4 if (pace == "good" and word_count >= 12) else (3 if word_count >= 7 else 2)
            g_stars = 4 if word_count >= 12 else 3
            fb = (
                f"बहुत बढ़िया! तुमने {word_count} शब्द साफ़ बोले। इसी तरह छोटे और साफ़ वाक्य बोलते रहो।"
                if lang == "hi"
                else f"Well done! You spoke {word_count} words clearly at a {pace} pace. Keep practising short, clear sentences."
            )
            better = "I am learning computer skills and I enjoy working carefully."
        return {
            "wpm": wpm,
            "speaking_pace": pace,
            "grammar_stars": g_stars,
            "fluency_stars": f_stars,
            "grammar_fixes": [],
            "better_phrase": better,
            "feedback_text": fb,
            "source": "rule",
        }

    def explain_term(self, query: str, lang: str = "hi") -> dict:
        """Explain a beginner computer/tech term using curated glossary + local AI when ready."""
        q = clean(query or "")  # " cursor kya hai " (whole words, so "ai" does not match "paint")
        matched = None
        for t in self.tech_terms:
            if f" {t['id']} " in q or any(clean(k) in q for k in t.get("keys", [])):
                matched = t
                break
        if matched:  # the written, teacher-checked explanation always wins
            return {"id": matched["id"], "title": matched["title"], "text": matched["say"], "source": "glossary",
                    "simple": matched.get("simple"), "example": matched.get("example")}
        if self.ready and self.may_teach and not self.safety.check_input(query):
            language = "Hindi" if lang == "hi" else "English"
            fact = ""
            if lang == "hi":
                sys_prompt = (
                    "/no_think\nतुम " + brand.HI + " हो। तुम गाँव या सरकारी स्कूल के बच्चे से रोज़ की बोलचाल वाली बिल्कुल आसान हिंदी में बात कर रही हो। "
                    "2 छोटे वाक्यों में बताओ: यह क्या है और इसे किस काम के लिए इस्तेमाल करते हैं। "
                    "कठिन या किताबी शब्द (जैसे 'नवीनतम', 'नियमित', 'उपयोगकर्ता', 'प्रक्रिया') बिल्कुल मत बोलो। "
                    "एक ही बात दो बार मत दोहराओ और अंग्रेज़ी में मत लिखो।"
                )
                user_q = f"आसान बोलचाल की हिंदी में समझाओ: {matched['title']['hi'] if matched else query}"
            else:
                sys_prompt = (
                    "/no_think\nYou are " + brand.EN + " teaching a student who has NEVER used a laptop before. "
                    "Explain in 2 to 3 complete, very simple sentences in English: first say what it is, then give an "
                    "everyday real-life example (like opening a notebook or pressing a doorbell) so a beginner gets it."
                )
                user_q = f"Explain simply for a complete beginner: {matched['title']['en'] if matched else query}"
            if fact:
                sys_prompt += f" Helpful fact: {fact}"
            try:
                out = self._chat(user_q, "tech terms", language, max_tokens=140, system=sys_prompt)
                if self.safety.check_output(out, max_sentences=4) and plain_reply(out, lang):
                    return {"id": matched["id"] if matched else "custom", "title": matched["title"] if matched else query,
                            "text": out, "source": "ai"}
            except Exception as e:  # noqa: BLE001
                self.log(f"llm explain_term: {e}")
        if matched:
            return {"id": matched["id"], "title": matched["title"], "text": matched["say"], "source": "glossary"}
        return {"id": "unknown", "title": query, "text": self.faq.get("unknown") or self.safety.messages["unknown"], "source": "none"}

    def try_prompt(self, prompt: str, lang: str) -> dict:
        """Stage 3: run the child's own (already coached) prompt on the offline model, kept short and safe."""
        from .prompting import TRY_SYSTEM
        blocked = self.safety.check_input(prompt)
        if blocked:
            return {"text": self.safety.messages[blocked], "source": "safety"}
        if not self.ready:
            return {"text": None, "source": "none"}
        language = "Hindi" if lang == "hi" else "English"
        refusal = self.safety.messages["unknown"]["hi" if lang == "hi" else "en"]
        try:
            out = self._chat(prompt[:600], "practising AI prompts", language, max_tokens=160, timeout=25.0,
                             system=TRY_SYSTEM.format(language=language, refusal=refusal))
            if out and self.safety.check_output(out, max_sentences=8):
                return {"text": out, "source": "ai"}
        except Exception as e:  # noqa: BLE001
            self.log(f"llm try_prompt: {e}")
        return {"text": None, "source": "none"}

    def tip(self, kind: str, text: str, lang: str) -> dict:
        """One improvement tip for a student's email or interview answer."""
        if not (self.ready and self.may_teach) or self.safety.check_input(text):
            return {"text": None, "source": "none"}
        language = "Hindi" if lang == "hi" else "English"
        try:
            out = self._chat(
                text[:1200],
                kind,
                language,
                max_tokens=60,
                system=TIP_SYSTEM.format(kind=kind, language=language),
            )
            if self.safety.check_output(out, max_sentences=2) and plain_reply(out, lang):
                return {"text": out, "source": "ai"}
        except Exception as e:  # noqa: BLE001
            self.log(f"llm tip: {e}")
        return {"text": None, "source": "none"}
