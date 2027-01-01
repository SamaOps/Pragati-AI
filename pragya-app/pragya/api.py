"""
The bridge between the screens (ui/) and the laptop. Every public method here can be called
from JavaScript as `await window.pywebview.api.<name>(...)`.

Keep internal objects in underscore attributes: pywebview exposes public attributes to JS.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from . import __version__, actions, display_version, paths
from .llm import Helper, detect_hardware_tier
from .qa import clean
from .safety import Safety
from .store import Store
from .stt import STT
from .sync import SyncManager
from .tts import TTS, load_config, load_voice
from .updater import AutoUpdater, _ver_tuple


class Api:
    def __init__(self, store: Store, log=print):
        self._log = log
        self._store = store
        self._window = None
        self._coach_prev = None
        self._current = None  # the student using the laptop now (shared with the desktop agent)
        self._resume = None  # where the lessons window opens again after a Live Task or the tour
        self._agent = None
        self._teacher_authed = False
        self._exit_to_orb = None
        self._stop_other = None  # set by the floating helper: stops its voice
        self._on_wake = lambda: self._js("window.Pragya && Pragya.onWake()")
        cfg = load_config(paths.install_dir() / "pragya.config.json")
        self._cfg = cfg
        store.share_names(bool(cfg.get("sync_student_names", False)))
        self._safety = Safety(paths.CONTENT_DIR)
        self._stt = STT(paths.MODELS_DIR, paths.BIN_DIR, log=log, ram_gb=detect_hardware_tier().get("ram_gb"),
                        whisper_model=str(cfg.get("whisper_model", "")), speed_file=paths.data_dir() / "listening.json")
        self._tts = TTS(paths.MODELS_DIR, paths.BIN_DIR, cfg, log=log, voice=load_voice(paths.CONTENT_DIR))
        self._helper = Helper(paths.CONTENT_DIR, paths.MODELS_DIR, paths.BIN_DIR, self._safety, log=log)
        if cfg.get("llm_model"):  # a teacher/IT person picked the model file by name
            from .llm import choose_model
            self._helper.model = choose_model(paths.MODELS_DIR / "llm", self._helper.hw.get("ram_gb", 4.0),
                                              str(cfg["llm_model"]))
        self._helper.may_teach = bool(cfg.get("ai_teaching", False))  # see docs/IMPROVEMENT_PLAN.md
        # New questions ("what is Bluetooth?") are answered by the offline AI, checked for safety and language,
        # saved, and listed for the teacher to keep or remove. "ai_answers": false turns this off.
        from .ai_memory import AiMemory
        self._helper.may_answer = bool(cfg.get("ai_answers", True))
        self._helper.memory = AiMemory(paths.data_dir() / "ai_answers.json")
        # Questions the answer bank could not answer go to the team; their approved answers come back (answers.py)
        from .answers import ApprovedAnswers
        self._helper.approved = ApprovedAnswers(paths.data_dir() / "approved_answers.json")
        self._helper.on_question = self._report_question
        # Computer studies for Classes 5-12: the copy in the app, or a newer one downloaded earlier (works offline)
        from .syllabus import Syllabus
        self._syllabus = self._helper.syllabus = Syllabus(paths.CONTENT_DIR / "syllabus.json", paths.data_dir() / "syllabus.json", log=log)
        self._helper.configure_online(
            os.environ.get("PRAGYA_SYNC_URL") or cfg.get("sync_url") or "",
            os.environ.get("PRAGYA_SYNC_TOKEN") or cfg.get("sync_token") or "",
            laptop_headers=lambda: {"X-Laptop-Id": store.get_setting("laptop_id"), "X-Laptop-Key": store.laptop_key()},
        )
        self._updater = AutoUpdater(paths.install_dir(), paths.UI_DIR, cfg, log=log)
        self._sync = SyncManager(store, cfg, log=log, update_state=lambda: dict(self._updater.state),
                                 answers=self._helper.approved, syllabus=self._syllabus,
                                 on_syllabus=lambda: self._js("window.Pragya && Pragya.loadSyllabus && Pragya.loadSyllabus()"),
                                 on_online=self._on_sync_online)
        self._first_words = threading.Event()
        curriculum = json.loads((paths.CONTENT_DIR / "curriculum.json").read_text(encoding="utf-8"))
        self._lesson_ids = [l["id"] for lv in curriculum["levels"] for l in lv["lessons"]]

    # ------------------------------------------------------------ lifecycle
    def _attach(self, window) -> None:
        self._window = window

    def voice_heard(self) -> None:
        """Didi's first word has sounded (either window)."""
        self._first_words.set()

    def _start_background(self) -> None:
        """Start sync & updater immediately, then load heavy speech/AI models in the background."""
        self._sync.start()
        self._updater.start()

        from . import winfix
        spare = winfix.spare_whispers(paths.MODELS_DIR)
        if spare:
            self._log(f"models: {', '.join(spare)} not copied; listening with the other Whisper model (it may be slower)")
        self._setup_problems = winfix.check_models(paths.MODELS_DIR, ignore=spare)  # quick: the windows show it from the start
        for p in self._setup_problems:
            self._log(f"setup problem: {p}")
        threading.Thread(target=winfix.unblock_tree, args=(paths.install_dir(), paths.data_dir(), __version__, self._log),
                         name="setup-unblock", daemon=True).start()

        if self._syllabus:
            threading.Thread(target=self._syllabus.warm_up, name="syllabus-index", daemon=True).start()

        def work():
            # Her first words come first: loading the big listening model at the same moment made her start seconds later.
            self._stt.warm_up(before_whisper=lambda: self._first_words.wait(10))
            self._helper.start()
        threading.Thread(target=work, daemon=True).start()

    def _shutdown(self) -> None:
        try:
            self._store.close_open_sessions()
        except Exception:  # noqa: BLE001
            pass
        try:
            self._sync.flush()  # a laptop set up and closed within minutes still reaches the dashboard
        except Exception:  # noqa: BLE001  never block closing
            pass
        self._sync.stop()
        self._updater.stop()
        self._updater.launch_staged(delay_s=2.0)
        self._helper.stop()

    def _on_sync_online(self, info: dict) -> None:
        from . import __version__
        latest = str((info or {}).get("latest_version") or "").strip().lstrip("vV")
        force = bool(latest and _ver_tuple(latest) > _ver_tuple(__version__))
        self._updater.wake(force=force, server_version=latest)

    def _kick_sync(self) -> None:
        sync = getattr(self, "_sync", None)
        if sync is not None:
            sync.kick()

    def _current_student(self):
        """{"id", "name", "lang", "dir"} of the student logged in on the lessons screen, or None."""
        s = self._current
        if not s:
            return None
        return {"id": s["id"], "name": s["name"], "lang": s.get("lang", "hi"), "cls": int(s.get("cls") or 0),
                "dir": str(paths.student_folder(s["name"], s["id"]))}

    def _js(self, code: str) -> None:
        if self._window:
            try:
                self._window.evaluate_js(code)
            except Exception:  # noqa: BLE001
                pass

    # ------------------------------------------------------------ boot
    def _school_from_config(self) -> None:
        """"school_udise" in pragya.config.json: a laptop the team prepared is registered by itself, so students only
        make their own profile and never see the school form. Never moves a laptop that already has a school."""
        code = self._cfg.get("school_udise")
        if not code or self._store.get_setting("school_setup_done") == "1":
            return
        try:
            self.get_schools(online=False)
            r = self.save_school_setup({"udise": str(code)})
            if not r.get("ok"):
                self._log(f"school from settings not used: {r.get('error')}")
        except Exception as e:  # noqa: BLE001 - the form is still there
            self._log(f"school from settings not used: {type(e).__name__}")

    RESUME_FOR = 30 * 60  # a Live Task hand-back is kept this long (seconds)

    def _take_resume(self) -> dict | None:
        """Only the child coming back from a Live Task they started goes straight back to their own page.
        Any other opening (पाठ और यात्रा on the floating Didi, a new start) shows "who is learning today?":
        one laptop is shared by many children, and the next child must never land in someone else's profile."""
        r, self._resume = self._resume, None
        if not r or time.monotonic() - r.get("at", 0) > self.RESUME_FOR:
            return None
        return {"sid": r["sid"], "screen": r["screen"]}

    def boot(self) -> dict:
        self._school_from_config()
        return {
            "resume": self._take_resume(),
            "version": __version__,
            "version_label": display_version(),
            "setup_problems": list(getattr(self, "_setup_problems", []) or []),
            "os": "windows" if actions.IS_WIN else "other",
            "stt": self._stt.capabilities(),
            "tts": self._tts.capabilities(),
            "ai": {
                "installed": bool(self._helper.model and (self._helper.server_exe or self._helper._llama_cpp is not None)),
                "ready": self._helper.ready,
                "teaching": self._helper.may_teach,
                "hw": self._helper.hw,
            },
            "laptop_id": self._store.get_setting("laptop_id"),
            "wake_word": self._store.get_setting("wake_word") == "1" and bool(self._cfg.get("wake_word_allowed", False)),
            "wake_word_allowed": bool(self._cfg.get("wake_word_allowed", False)),
            "school": self._store.get_setting("school_name") or "",
            "school_udise": self._store.get_setting("school_udise") or "",
            "school_setup_done": self._store.get_setting("school_setup_done") == "1",
            "school_setup_deferred": self._store.get_setting("school_setup_deferred") == "1",
            "school_details": self._store.current_school(),
            "sync_names": self._store.sync_names,
            "autostart": self._autostart(),
            "agent": self._agent is not None,
            "voice_prefs": self.get_voice_prefs(),
        }

    @staticmethod
    def _autostart() -> bool:
        from .agent import winos

        return winos.autostart_enabled()

    def status(self) -> dict:
        return {"ai_ready": self._helper.ready}

    # ------------------------------------------------------------ students and progress
    def students(self) -> list:
        cards = self._store.student_cards()
        return [{**s, **cards.get(s["id"], {})} for s in self._store.students()]

    def create_student(self, data: dict) -> dict:
        s = self._store.create_student(data.get("name", ""), data.get("cls", 0), data.get("lang", "hi"),
                                       data.get("avatar", ""), data.get("experience", "never"))
        paths.student_folder(s["name"], s["id"])
        self._store.log(s["id"], "profile_created")
        self._kick_sync()
        return s

    def update_student(self, sid: str, data: dict) -> dict:
        data = dict(data or {})
        if "cls" in data:
            try:
                data["cls"] = int(data["cls"])
            except (TypeError, ValueError):
                data.pop("cls")
        st = self._store.update_student(sid, **data)
        if self._current and self._current.get("id") == sid and st:
            self._current = st  # a new class or language counts from the next question
        return st

    _syllabus = None

    def _class_lessons(self) -> dict:
        return self._syllabus.lessons_by_class() if self._syllabus else {}

    def syllabus(self) -> dict:
        """The computer syllabus for all classes (the screens build the class lessons from it)."""
        return self._syllabus.data if self._syllabus else {}

    def start_session(self, sid: str) -> int:
        self._current = self._store.student(sid)
        self._helper.clear_history()
        if self._agent and self._current:
            self._agent.lang = self._current.get("lang") or self._agent.lang
        return self._store.start_session(sid)

    def end_session(self, session_id: int) -> None:
        if self._current:
            self._helper.clear_history(f"{self._current['id']}:")
        self._current = None
        if session_id:
            self._store.end_session(session_id)

    def progress(self, sid: str) -> dict:
        return self._store.progress(sid)

    def record(self, sid: str, lesson_id: str, passed: bool, stars: int, detail: dict | None = None) -> dict:
        return self._store.record_attempt(sid, lesson_id, passed, stars, detail)

    # ------------------------------------------------------------ Pragati didi: the child's own progress
    @staticmethod
    def _today() -> str:
        from .store import now
        return now()[:10]

    def learner_summary(self, sid: str) -> dict:
        if not self._store.student(sid):
            return {"ok": False}
        today = self._today()
        return dict(self._store.learner_summary(sid, today), ok=True, today=today,
                    greeted_today=self._store.get_setting(f"greeted:{sid}") == today)

    def mark_greeted(self, sid: str) -> dict:
        """She has welcomed this child today. Kept on this laptop only (the window forgets everything when it closes)."""
        if not self._store.student(sid):
            return {"ok": False}
        self._store.set_setting(f"greeted:{sid}", self._today())
        return {"ok": True}

    def award_badge(self, sid: str, badge_id: str) -> dict:
        return {"ok": True, "new": self._store.award_badge(sid, str(badge_id))}

    def log_skill(self, sid: str, skill: str, metric: str, value: float, lesson_id: str | None = None) -> dict:
        if not self._store.student(sid) or not isinstance(value, (int, float)):
            return {"ok": False}
        self._store.add_skill(sid, str(skill), str(metric), float(value), lesson_id)
        return {"ok": True}

    def log_help(self, sid: str, lesson_id: str | None, step: int, kind: str, level: int = 0, seconds: int = 0) -> dict:
        if not self._store.student(sid):
            return {"ok": False}
        self._store.log_help(sid, lesson_id, step, str(kind), level, seconds)
        return {"ok": True}

    def save_survey(self, sid: str, wave: str, answers: dict) -> dict:
        return {"ok": self._store.save_survey(sid, str(wave), answers if isinstance(answers, dict) else {})}

    def start_warmup(self, sid: str, game: str) -> dict:
        if self._store.student(sid):
            self._store.mark_warmup(sid, self._today(), str(game))
        return {"ok": True}

    def close_day(self, sid: str, lessons: int, goal_next: str) -> dict:
        if not self._store.student(sid):
            return {"ok": False}
        self._store.close_day(sid, self._today(), int(lessons or 0), str(goal_next or ""))
        return {"ok": True}

    def lock_tomorrow_target(self, sid: str, day: str, plan: dict) -> dict:
        from datetime import date, timedelta
        target_day = str(day or "")[:10]
        if not target_day:
            target_day = (date.fromisoformat(self._today()) + timedelta(days=1)).isoformat()
        return self._store.lock_day_target(sid, target_day, plan)

    def live_tasks(self, sid: str | None = None) -> list[dict]:
        """Return all Live Tasks (missions) with per-student completion state."""
        try:
            agent_cfg = json.loads((paths.CONTENT_DIR / "agent.json").read_text(encoding="utf-8"))
            missions = agent_cfg.get("missions", [])
        except (OSError, ValueError):
            missions = []
        done = set()
        if sid and self._store.student(sid):
            prog = self._store.progress(sid)
            done |= {k.split(":", 1)[1] for k, v in prog.items()
                     if k.startswith("mission:") and v.get("status") == "done"}
        if self._agent:
            done |= self._agent.missions_done()
        return [{"id": m["id"], "title": m["title"], "goal": m["goal"], "level": m.get("level", 1),
                 "done": m["id"] in done} for m in missions]

    def start_live_task(self, task_id: str | None = None) -> dict:
        """Launch a real-laptop Live Task from the lessons window (hands off to the floating helper)."""
        if not self._agent:
            return {"ok": False, "sim": True}
        self._switching_to_orb = True
        self._resume = {"sid": self._current["id"], "screen": "livetasks", "at": time.monotonic()} if self._current else None
        if self._exit_to_orb:
            self._exit_to_orb()
        threading.Thread(target=self._agent.start_live_task, args=(task_id,), daemon=True).start()
        return {"ok": True}

    def start_tour(self) -> dict:
        """Launch the interactive laptop screen tour from the lessons window."""
        if not self._agent:
            return {"ok": False, "sim": True}
        self._switching_to_orb = True
        if self._exit_to_orb:
            self._exit_to_orb()
        threading.Thread(target=self._agent.start_guide, args=("desktop_tour",), daemon=True).start()
        return {"ok": True}

    def save_note(self, sid: str, name: str, text: str) -> dict:
        """Day 1: the child's first page ("Mera Naam") saved as a real file in their own folder."""
        s = self._store.student(sid)
        safe = "".join(c for c in str(name or "") if c.isalnum() or c in " -_").strip()[:40]
        if not s or not safe:
            return {"ok": False}
        folder = paths.student_folder(s["name"], s["id"])
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{safe}.txt").write_text(str(text or "")[:2000], encoding="utf-8")
            return {"ok": True, "file": f"{safe}.txt"}
        except OSError as e:
            self._log(f"save_note: {e}")
            return {"ok": False}

    def save_project(self, sid: str, name: str, html: str) -> dict:
        """Capstone: the child's project page saved as a real .html file in their folder (opens in any browser)."""
        s = self._store.student(sid)
        safe = "".join(c for c in str(name or "") if c.isalnum() or c in " -_").strip()[:40]
        if not s or not safe:
            return {"ok": False}
        folder = paths.student_folder(s["name"], s["id"])
        try:
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{safe}.html").write_text(str(html or "")[:60000], encoding="utf-8")
            return {"ok": True, "file": f"{safe}.html"}
        except OSError as e:
            self._log(f"save_project: {e}")
            return {"ok": False}

    def save_typing_session(self, sid: str, data: dict) -> dict:
        r = self._store.add_typing_session(sid, data if isinstance(data, dict) else {})
        return {"ok": bool(r), "session": r, "stats": self._store.typing_stats(sid, self._today()) if r else None}

    def typing_course(self, sid: str) -> dict:
        return self._store.typing_course(sid) if self._store.student(sid) else {}

    def save_typing_course(self, sid: str, data: dict) -> dict:
        if not self._store.student(sid):
            return {}
        return self._store.save_typing_course(sid, data if isinstance(data, dict) else {})

    def my_words(self, sid: str) -> dict:
        return self._store.my_words(sid) if self._store.student(sid) else {}

    def set_my_words(self, sid: str, words: dict) -> dict:
        if not self._store.student(sid):
            return {"ok": False}
        return {"ok": True, "words": self._store.set_my_words(sid, words if isinstance(words, dict) else {})}

    def check_prompt(self, sid: str, prompt: str) -> dict:
        from .prompting import check_prompt
        r = check_prompt(prompt)
        if self._store.student(sid) and r["words"] >= 4:
            self._store.add_skill(sid, "prompt", "parts", r["score"])
        return r

    def try_prompt(self, sid: str, prompt: str, lang: str) -> dict:
        from .prompting import check_prompt
        if check_prompt(prompt)["score"] < 3:  # didi coaches first: the AI runs only a complete prompt
            return {"text": None, "source": "coach"}
        r = self._helper.try_prompt(str(prompt or ""), lang)
        self._store.log(sid, "prompt_try", {"source": r["source"]})
        return r

    def rate(self, sid: str, lesson_id: str, face: int) -> None:
        self._store.rate(sid, lesson_id, face)

    def log_event(self, sid: str | None, kind: str, detail=None) -> None:
        self._store.log(sid, kind, detail)

    # ------------------------------------------------------------ voice
    def explain(self, sid, said: str, lang: str, mode: str = "simpler", topic: str = "") -> dict:
        """The child said "समझ नहीं आया" / "example दो" and no simpler line is written: ask the AI."""
        r = self._helper.explain(str(said or ""), lang, mode, topic)
        if r.get("ok"):
            self._store.log(sid, "explain_ai", {"mode": mode, "topic": topic})
        return r

    REHEAR_MIN_CONF = 0.6

    def listen(self, lang: str, phrases: list | None = None, max_seconds: float = 8.0, mode: str = "auto",
               expect: list | None = None) -> dict:
        """`expect`: the answers this screen is waiting for (quiz options, "yes"/"no", a word to repeat).
        They are tried first as a closed list, and given to Whisper as spelling hints."""
        def partial(text):
            self._js(f"window.Pragya && Pragya.onPartial({json.dumps(text, ensure_ascii=False)})")
        def heard():
            self._js("window.Pragya && Pragya.onHeard && Pragya.onHeard()")
        if mode == "read":  # reading a sentence aloud: no command words, no second guess, the sentence as hints
            hints = [str(w).strip()[:300] for w in (expect or []) if str(w).strip()][:2]
            return self._stt.listen("en", None, float(max_seconds), on_partial=partial, mode="read", commands=None, hints=hints or None,
                                    on_heard=heard)
        want = [str(w).strip().lower()[:40] for w in (expect or []) if str(w).strip()][:30]
        deva = lambda p: any("\u0900" <= c <= "\u097f" for c in p)  # noqa: E731
        mine = [w for w in want if (deva(w) if lang == "hi" else not deva(w))]
        commands = None if phrases else mine + [c for c in self._command_phrases(lang) if c not in mine]
        r = self._stt.listen(lang, phrases or None, float(max_seconds), on_partial=partial, mode=mode,
                             commands=commands, hints=want or None, on_heard=heard)
        text = (r.get("text") or "").lower()
        if phrases or not r.get("ok") or any(w in text for w in want) or self._understood(r.get("text", "")):
            return r
        # The words made no sense to us: hear the same recording again with only words we know.
        again = self._stt.rehear(self._vocab(lang))
        # Only when the second hearing is sure: a forced guess turned unclear sounds into "हां" (log, 10 Dec).
        if again and again.get("text") and again.get("conf", 0) >= self.REHEAR_MIN_CONF and self._understood(again["text"]):
            again["first"] = r.get("text", "")
            self._log(f"stt: second pass {r.get('text')!r} -> {again['text']!r}")
            return again
        if r.get("engine") == "whisper" and float(r.get("conf") or 1.0) < 0.35 and mode != "read":
            # Very unsure and nothing we know: treat it as not heard, so Didi asks again instead of acting on a guess.
            self._log(f"stt: too unsure ({r.get('conf')}), asking again: {r.get('text')!r}")
            return dict(r, text="", unsure=True, heard=r.get("text", ""))
        return r

    def _command_phrases(self, lang: str) -> list[str]:
        """Command phrases in the recogniser's script: Devanagari for Hindi, English words for English."""
        deva = lambda p: any("\u0900" <= c <= "\u097f" for c in p)  # noqa: E731
        return [p for p in self._intent_phrases() if (deva(p) if lang == "hi" else not deva(p))]

    def _understood(self, text: str) -> bool:
        """True if the text is a command we know or a question we can answer."""
        if not text.strip():
            return False
        t = clean(text)
        if any(f" {p} " in t for p in self._intent_phrases()):
            return True
        return bool(self._helper.qa.match(text).get("found"))

    def _intent_phrases(self) -> list[str]:
        if not hasattr(self, "_intents_cache"):
            d = json.loads((paths.CONTENT_DIR / "intents.json").read_text(encoding="utf-8"))
            self._intents_cache = sorted({clean(p).strip() for it in d["intents"]
                                          for k in ("en", "roman", "hi") for p in it.get(k, [])} - {""})
        return self._intents_cache

    def _vocab(self, lang: str) -> list[str]:
        """Every word Pragati knows in this language: answer-bank words and command words."""
        cache = self.__dict__.setdefault("_vocab_cache", {})
        if lang not in cache:
            kb = self._helper.faq
            texts = [p for v in kb.get("syn", {}).values() for p in v]
            for it in kb.get("items", []):
                texts += it.get("k", []) + [it.get("t", {}).get(lang, "")]
            texts += self._intent_phrases()
            words = {w for t in texts for w in clean(t).split()}
            deva = lambda w: any("\u0900" <= c <= "\u097f" for c in w)  # noqa: E731
            cache[lang] = sorted(w for w in words if not w.isdigit() and (deva(w) if lang == "hi" else not deva(w)))
        return cache[lang]

    def finish_listen(self) -> None:
        self._stt.finish()

    def cancel_listen(self) -> None:
        self._stt.cancel()

    def get_voice_prefs(self) -> dict:
        raw_rate = self._store.get_setting("voice_rate")
        try:
            rate = float(raw_rate) if raw_rate else 1.0
        except ValueError:
            rate = 1.0
        return {
            "muted": self._store.get_setting("voice_muted") == "1",
            "rate": rate if rate in (0.8, 1.0, 1.35) else 1.0,
            "quiet_mic": self._store.get_setting("quiet_mic") == "1",
        }

    def set_voice_prefs(self, data: dict) -> dict:
        if not isinstance(data, dict):
            return self.get_voice_prefs()
        if "muted" in data:
            self._store.set_setting("voice_muted", "1" if data["muted"] else "0")
        if "rate" in data:
            try:
                r = float(data["rate"])
                if r in (0.8, 1.0, 1.35):
                    self._store.set_setting("voice_rate", str(r))
            except (TypeError, ValueError):
                pass
        if "quiet_mic" in data:
            self._store.set_setting("quiet_mic", "1" if data["quiet_mic"] else "0")
        return self.get_voice_prefs()

    def open_mic_settings(self) -> bool:
        """Open Windows/macOS microphone privacy settings so a teacher or student can allow mic access."""
        import subprocess
        import sys
        try:
            if os.name == "nt":
                os.startfile("ms-settings:privacy-microphone")  # type: ignore[attr-defined]
                return True
            if sys.platform == "darwin":
                subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone"])
                return True
        except Exception:  # noqa: BLE001
            pass
        return False

    def speak(self, text: str, lang: str, rate: float = 1.0) -> dict:
        return self._tts.synth(text, lang, float(rate))

    def voice_said(self, text: str) -> None:
        """The lessons window started speaking: the mic must not take these words for the child's."""
        self._stt.note_said(text)

    def voice_log(self, msg: str) -> None:
        """The window's voice reports a problem (Swara would not load or play): one short line in pragya.log."""
        self._log(f"voice[lessons]: {str(msg)[:300]}")

    def voice_start(self) -> None:
        """The lessons window started talking: the floating helper stops, so only one voice is heard."""
        if self._stop_other:
            self._stop_other()

    def set_wake(self, enabled: bool, lang: str = "hi") -> dict:
        if enabled and not self._cfg.get("wake_word_allowed", False):
            # Pilot setting: in a classroom of children talking, she wakes by mistake. Tap the orb instead.
            self._store.set_setting("wake_word", "0")
            return {"ok": False, "reason": "wake word is switched off in pragya.config.json"}
        self._store.set_setting("wake_word", "1" if enabled else "0")
        self._stt.set_wake(bool(enabled), lang, on_wake=lambda: self._on_wake())
        return {"ok": self._stt.capabilities()["available"]}

    def ask(self, sid: str | None, question: str, lang: str, level_id: str | None = None,
            lesson_title: str = "") -> dict:
        import time as _t
        t0 = _t.monotonic()
        scope = f"{sid or 'guest'}:lessons"
        st = self._store.student(sid) if sid else None
        res = self._helper.ask(question, lang, level_id, lesson_title, scope=scope, name=(st or {}).get("name", ""),
                               cls=int((st or {}).get("cls") or 0))
        if res.get("source") in ("faq", "school", "approved", "syllabus") or res.get("saved"):  # so "example do" next knows what it is about
            t = res.get("text")
            self._helper._remember(question, (t.get(lang) or t.get("en", "")) if isinstance(t, dict) else str(t or ""), scope)
        if sid and res.get("source") == "chat":
            self._learn_likes(sid, str(res.get("id") or ""))
        ms = int((_t.monotonic() - t0) * 1000)
        self._store.log(sid, "help", {"source": res["source"], "flag": res.get("flag", "")})
        self._store.log_turn(sid, "lessons", question, 1.0, "ask", res["source"], ms)
        return res

    def _learn_likes(self, sid: str, chat_id: str) -> None:
        """"मुझे क्रिकेट पसंद है", "डॉक्टर बनना है": Didi remembers it (in the child's own words list, kept on this
        laptop, never uploaded) and brings it up later, in praise and when she welcomes the child back."""
        key, _, idx = chat_id.partition(":")
        field = {"interest": "likes", "dream": "dream"}.get(key)
        if not field or not idx.isdigit() or not self._store.student(sid):
            return
        try:
            answers = self._helper.chat.follow[key]["answers"]
            word = str(answers[int(idx)]["when"][0])
        except (AttributeError, KeyError, IndexError, TypeError, ValueError):
            return
        if word in ("pata nahi",):
            return
        words = self._store.my_words(sid)
        known = {str(a["when"][0]) for k in ("interest", "dream") for a in self._helper.chat.follow[k]["answers"]}
        if words.get(field) and words[field] not in known:  # the child typed their own words: keep them
            return
        words[field] = word
        self._store.set_my_words(sid, words)

    def _report_question(self, question: str, lang: str, res: dict, scope: str, name: str = "") -> None:
        """Queue a question the answer bank could not answer for the team (no name, no student id)."""
        from .answers import question_event
        sid = scope.split(":")[0]
        st = self._store.student(sid) if sid and sid != "guest" else None
        text = res.get("text")
        answer = text if res.get("source") == "ai" and isinstance(text, str) else ""
        ev = question_event(question, lang, res.get("source", ""), answer, int((st or {}).get("cls") or 0),
                            name or (st or {}).get("name", ""), scope.split(":")[-1])
        if ev:
            self._store.enqueue_sync("question", ev)

    def start_guide(self, gid: str) -> dict:
        """'Show me on my laptop' from an answer: the desktop helper walks the student through it."""
        if not self._agent:
            return {"ok": False}
        threading.Thread(target=self._agent.start_guide, args=(gid,), daemon=True).start()
        return {"ok": True}

    def coach_tip(self, kind: str, text: str, lang: str = "en") -> dict:
        kind = {"email": "email", "interview": "interview answer"}.get(kind, "answer")
        return self._helper.tip(kind, str(text), lang)

    def evaluate_speech(self, sid: str | None, lesson_id: str, prompt: str, transcript: str,
                        seconds: float = 10.0, lang: str = "en") -> dict:
        """Evaluate B2/B3 spoken English answer and record it."""
        res = self._helper.evaluate_speech(prompt, transcript, float(seconds), lang)
        if sid:
            self._store.log(sid, "speaking", {
                "lesson_id": lesson_id,
                "wpm": res["wpm"],
                "grammar_stars": res["grammar_stars"],
                "fluency_stars": res["fluency_stars"],
                "source": res["source"],
            })
        return res

    def agent_command(self, text: str, lang: str = "hi") -> dict:
        """Route a voice/text command through the Siri/Jarvis AI agent (also works in dev_server)."""
        import time as _t
        t0 = _t.monotonic()
        sid = self._current["id"] if self._current else None
        scope = f"{sid or 'guest'}:desktop"
        if self._agent:
            self._agent.lang = lang
            kind = self._agent.handle(text)
            self._store.log_turn(sid, "desktop", text, 1.0, kind, "agent", int((_t.monotonic() - t0) * 1000))
            return {"ok": True, "kind": kind}
        routed = self._helper.route_command(text, lang, "Lessons", scope=scope)
        if routed:
            self._store.log_turn(sid, "desktop", text, 1.0, routed.get("action", ""), "ai", int((_t.monotonic() - t0) * 1000))
            return {"ok": True, **routed}
        ans = self._helper.ask(text, lang, None, "using a laptop", scope=scope, name=(self._current or {}).get("name", ""))
        self._store.log_turn(sid, "desktop", text, 1.0, "answer_question", ans.get("source", "none"), int((_t.monotonic() - t0) * 1000))
        return {"ok": True, "action": "answer_question", "reply": ans.get("text"), "source": ans.get("source")}

    def exit_to_orb(self) -> dict:
        if self._exit_to_orb:
            self._switching_to_orb = True
            self._exit_to_orb()
            return {"ok": True}
        return {"ok": False}

    # ------------------------------------------------------------ real laptop actions
    def open_app(self, name: str) -> dict:
        return actions.open_app(name)

    def open_student_folder(self, sid: str) -> dict:
        s = self._store.student(sid)
        if not s:
            return {"ok": False}
        return actions.open_folder(paths.student_folder(s["name"], s["id"]))

    def check(self, sid: str, spec: dict) -> dict:
        s = self._store.student(sid)
        if not s:
            return {"ok": False, "detail": "no student"}
        return actions.check(spec or {}, paths.student_folder(s["name"], s["id"]))

    def coach(self, on: bool) -> None:
        """Shrink Pragati to a small always-on-top helper while the student uses a real app."""
        w = self._window
        if not w:
            return
        from .agent import winos

        try:
            if on and self._coach_prev is None:
                # A maximised window must leave that state first, or Windows makes it big again in a second.
                was_max = winos.is_maximized(w)
                if was_max:
                    w.restore()
                self._coach_prev = (w.width, w.height, w.x, w.y, was_max)
                sw, sh = winos.screen_area(self._log)
                cw, ch = 440, 330
                w.resize(cw, ch)
                w.move(max(0, sw - cw - 16), max(0, sh - ch - 64))
                w.on_top = True
            elif not on and self._coach_prev is not None:
                width, height, x, y, was_max = self._coach_prev
                self._coach_prev = None
                w.on_top = False
                w.resize(width, height)
                w.move(x, y)
                if was_max:
                    w.maximize()
        except Exception as e:  # noqa: BLE001
            self._log(f"coach: {e}")

    # ------------------------------------------------------------ teacher
    def _require_teacher(self) -> bool:
        return bool(self._teacher_authed)

    def teacher_login(self, pin: str) -> dict:
        res = self._store.check_teacher_pin(str(pin))
        if res.get("ok"):
            self._teacher_authed = True
        return res

    def teacher_logout(self) -> dict:
        self._teacher_authed = False
        return {"ok": True}

    def teacher_set_pin(self, pin: str) -> dict:
        if not self._require_teacher():
            return {"ok": False, "error": "teacher login required"}
        try:
            self._store.set_teacher_pin(str(pin))
            return {"ok": True}
        except ValueError as e:
            return {"ok": False, "error": str(e)}

    def teacher_overview(self) -> dict:
        if not self._require_teacher():
            return {"ok": False, "error": "teacher login required", "students": []}
        return self._store.overview(len(self._lesson_ids), self._class_lessons())

    def teacher_week(self, days: int = 7) -> dict:
        """The weekly mentor review: each child's week, and when the group was last reviewed."""
        if not self._require_teacher():
            return {"ok": False, "error": "teacher login required", "students": []}
        from datetime import datetime, timedelta, timezone
        since = (datetime.now(timezone.utc) - timedelta(days=max(1, min(int(days or 7), 60)))).isoformat()
        return {"ok": True, "since": since, "students": self._store.teacher_week(since),
                "last_review": self._store.last_mentor_review()}

    def teacher_mark_reviewed(self, note: str, students: int) -> dict:
        if not self._require_teacher():
            return {"ok": False, "error": "teacher login required"}
        return dict(self._store.mentor_review(note, students), ok=True)

    def teacher_history(self, sid: str) -> list:
        if not self._require_teacher():
            return []
        return self._store.attempts(sid)

    def teacher_settings(self, data: dict) -> dict:
        if not self._require_teacher():
            return {"ok": False, "error": "teacher login required"}
        if "school" in data:
            self._store.set_setting("school_name", str(data["school"])[:80])
        if "autostart" in data:
            from .agent import winos

            on = bool(data["autostart"])
            self._store.set_setting("autostart_explicit", "1" if on else "0")
            winos.set_autostart(on, paths.launch_command("--agent", "--startup"))
        if "wake_word" in data:
            self.set_wake(bool(data["wake_word"]), str(data.get("lang", "hi")))
        return {"ok": True}

    def export_csv(self) -> dict:
        if not self._require_teacher():
            return {"ok": False, "error": "teacher login required"}
        csv_text = self._store.export_csv(self._lesson_ids, self._class_lessons())
        name = f"pragya_{self._store.get_setting('laptop_id')}.csv"
        target = None
        if self._window:
            try:
                import webview

                res = self._window.create_file_dialog(webview.SAVE_DIALOG, save_filename=name,
                                                      directory=str(paths.documents_dir()))
                target = res if isinstance(res, str) else (res[0] if res else None)
            except Exception as e:  # noqa: BLE001
                self._log(f"export dialog: {e}")
        if not target:
            target = str(paths.documents_dir() / "Pragati" / name)
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        Path(target).write_text(csv_text, encoding="utf-8-sig")
        return {"ok": True, "path": target, "rows": csv_text.count("\n") - 1}

    # ------------------------------------------------------------ sync & auto-update
    def sync_status(self) -> dict:
        if not self._require_teacher():
            return {"ok": False, "error": "teacher login required"}
        return self._sync.status()

    def trigger_sync(self) -> dict:
        if not self._require_teacher():
            return {"ok": False, "error": "teacher login required"}
        return self._sync.sync_all()

    def check_update(self, install_now: bool = False) -> dict:
        if not self._require_teacher():
            return {"ok": False, "error": "teacher login required"}
        return self._updater.check_and_apply(launch_installer=bool(install_now))

    def update_ready(self) -> dict:
        """For the "Update ready" bar on the first page and on home: a newer version is downloaded and checked."""
        st = self._updater.state
        ready = st.get("status") == "installer_ready"
        return {"ready": ready, "version": str(st.get("latest") or "") if ready else ""}

    def install_update(self) -> dict:
        """"Update now": close the way the window's own X does (everything is saved and sent, then the installer starts);
        the installer opens the app again."""
        if not self.update_ready()["ready"] or self._window is None:
            return {"ok": False}
        self._updater.reopen = True
        threading.Timer(1.5, self._window.destroy).start()  # first let the page say what is happening
        return {"ok": True}

    # ------------------------------------------------------------ school setup (UDISE) and device
    def get_schools(self, online: bool = True) -> dict:
        """School list for the setup form: online, else saved copy, else the list shipped with the app."""
        from .schools import load_directory

        return load_directory(self._store, paths.CONTENT_DIR / "schools.json", online=bool(online))

    def get_device(self, redetect: bool = False) -> dict:
        """Serial number, MAC address, maker and model of this laptop (detected once, then saved)."""
        dev = self._store.device()
        if redetect or not dev or not (dev.get("serial_number") or dev.get("mac_address")):
            from . import device

            dev = self._store.save_device(device.detect(), detect_hardware_tier().get("ram_gb"))
        return {"ok": True, "laptop_id": self._store.get_setting("laptop_id"), **(dev or {})}

    def current_school(self) -> dict:
        return {"ok": True, "school": self._store.current_school(), "device": self._store.device()}

    def save_school_setup(self, data: dict) -> dict:
        """Register this laptop to a school from the directory. Only the UDISE is taken from the screen;
        every other detail comes from the saved directory, so the screen cannot forge them.
        Moving a laptop that already has a school needs the teacher PIN and {"change": true}."""
        if not isinstance(data, dict):
            return {"ok": False, "error": "school selection must be an object"}
        from .schools import clean_udise

        code = clean_udise(data.get("udise"))
        school = self._store.school(code[0]) if code else None
        if not school:
            return {"ok": False, "error": "select a school from the list"}
        current = self._store.current_school()
        if current and current.get("udise") == school["udise"]:
            return {"ok": True, "school": current["name"], "udise": current["udise"], "details": current, "unchanged": True}
        if current:
            if not (data.get("change") and self._require_teacher()):
                return {"ok": False, "error": "this laptop is already registered to another school; "
                                              "a teacher can change it from the teacher screen"}
            by = "teacher"
        else:
            by = "teacher" if self._require_teacher() else "installer"
        if not self._store.device():
            self.get_device()
        details = self._store.assign_school(school, by)
        self._kick_sync()  # the laptop shows on the dashboard now, not 5 minutes later
        return {"ok": True, "school": details["name"], "udise": details["udise"], "details": details}

    def teacher_school_history(self) -> list:
        if not self._require_teacher():
            return []
        return self._store.school_history()

    def defer_school_setup(self) -> dict:
        self._store.set_setting("school_setup_deferred", "1")
        return {"ok": True}
