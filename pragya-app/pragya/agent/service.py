"""
Glue for the desktop agent: the floating orb window, the global hotkey, the wake word,
and the link to the lessons window. Methods of OrbApi are callable from ui/orb.html.
"""
from __future__ import annotations

import json
import os
import threading
import time

from .. import paths
from . import winos
from .brain import Agent
from .overlay import Pointer

COLLAPSED = (84, 84)
EXPANDED = (440, 540)


class OrbApi:
    def __init__(self, main_api, open_lessons, log=print):
        self._main = main_api  # the lessons Api: shares speech, voice, AI helper, database
        self._open_lessons = open_lessons
        self._log = log
        self._win = None
        self._size = COLLAPSED
        self._os = winos.make_os(log)
        self._pointer = Pointer(log)
        self._agent = Agent(paths.CONTENT_DIR, self._os, self._pointer, self._push_say, self._push_ui,
                            ask=self._ask, safety=main_api._safety, store=main_api._store,
                            student=main_api._current_student, open_lessons=self._lessons,
                            route_ai=main_api._helper.route_command,
                            explain_term=main_api._helper.explain_term,
                            explain=main_api._helper.explain, log=log,
                            chat=getattr(main_api._helper, "chat", None))
        main_api._agent = self._agent
        main_api._stop_other = lambda: self._js("window.PragyaVoice && PragyaVoice.stop()")
        self._stop_other = None
        self._busy = False
        self._listen_no = 0
        self._listen_lock = threading.Lock()
        self._events: list[tuple[str, object]] = []
        self._ev_lock = threading.Lock()

    # ------------------------------------------------------------ python -> orb
    def _attach(self, window):
        self._win = window

    def _js(self, code):
        if self._win:
            try:
                self._win.evaluate_js(code)
            except Exception:  # noqa: BLE001
                pass

    def _push_say(self, msg, lang):
        with self._ev_lock:
            self._events.append(("say", {"msg": msg, "lang": lang}))
        self._js(f"Orb.say({json.dumps(msg, ensure_ascii=False)}, {json.dumps(lang)})")

    def _push_ui(self, state):
        with self._ev_lock:
            self._events.append(("ui", state))
        self._js(f"Orb.ui({json.dumps(state, ensure_ascii=False)})")

    def poll(self) -> list:
        """Drain pending say/ui events for HTTP-bridge clients."""
        with self._ev_lock:
            out = list(self._events)
            self._events.clear()
            return out

    def _ask(self, question, lang, context, on_think=None):
        s = self._main._current_student()
        scope = f"{s['id'] if s else 'guest'}:desktop"
        return self._main._helper.ask(question, lang, None, f"Windows desktop: {context}"[:80], on_think=on_think, scope=scope,
                                      name=(s or {}).get("name") or "", cls=int((s or {}).get("cls") or 0))

    def _lessons(self):
        threading.Thread(target=self._open_lessons, daemon=True).start()

    # ------------------------------------------------------------ games and videos come first
    def _helping(self) -> bool:
        """A live task or a step-by-step guide is running: the child needs to see her."""
        g = getattr(self._agent, "guide", None)
        return bool(getattr(self._agent, "live_task", None) or (g is not None and getattr(g, "active", False)))

    def watch_fullscreen(self, interval: float = 1.5) -> None:
        """A game or a video fills the screen: Didi steps out of the way (hidden, silent) and comes back as the
        small circle when it closes. She never stays on top of a game or talks over it."""
        if not self._os.real:
            return

        def run():
            hidden = False
            while True:
                time.sleep(interval)
                try:
                    if self._win is None:
                        continue
                    full = self._os.fullscreen_app()
                    if full and not hidden and self._main._window is None and not self._helping():
                        hidden = True
                        self._js("window.PragyaVoice && PragyaVoice.stop(); window.Orb && Orb.expand && Orb.expand(false)")
                        self._win.hide()
                        self._log("agent: a full-screen app is in front, Didi steps aside")
                    elif not full and hidden:
                        hidden = False
                        if self._main._window is None:  # the lessons window keeps her hidden while it is open
                            self._win.show()
                except Exception as e:  # noqa: BLE001
                    self._log(f"agent: full-screen watch: {e}")

        threading.Thread(target=run, daemon=True, name="fullscreen").start()

    # ------------------------------------------------------------ hotkey / wake word
    def _activate(self):
        """Ctrl+Space or the wake word: talk to the lessons screen if it is in front, else to the orb.
        Not over a full-screen game or video: children press Ctrl+Space while playing, and Didi popping up
        then was one of the first complaints from the field (Dec 2026)."""
        if self._os.fullscreen_app():
            self._log("agent: hotkey/wake ignored, a full-screen app is in front")
            return
        lw = self._main._window
        # While the main lessons window is open, the small orb window is hidden, so always talk to lessons.
        if lw is not None:
            self._main._js("window.Pragya && Pragya.listen()")
        else:
            self._js("Orb.listen()")

    # ------------------------------------------------------------ orb -> python
    def boot(self) -> dict:
        s = self._main._current_student()
        first = self._main._store.get_setting("agent_greeted") != "1"
        self._main._store.set_setting("agent_greeted", "1")
        if s:
            self._agent.lang = s.get("lang") or "hi"
        intro = self._agent.intro_message(first)
        # Started by Windows at login: stay small and silent until the child taps her (no surprise talking).
        quiet = bool(getattr(self._main, "_quiet_start", False))
        self._main._quiet_start = False
        return {"lang": self._agent.lang, "quiet": quiet, "hotkey": self._main._cfg.get("hotkey", "ctrl+space"),
                "stt": self._main._stt.capabilities(), "tts": self._main._tts.capabilities(),
                "voice_prefs": self._main.get_voice_prefs(),
                "pointer": self._pointer.ok, "real_os": self._os.real, "intro": intro,
                "setup_problems": list(getattr(self._main, "_setup_problems", []) or [])}

    def listen(self) -> dict:
        # Tapped again while she still works out the last words: the new tap wins. (It used to do nothing.)
        self._listen_no = mine = self._listen_no + 1
        if self._busy:
            self._main._stt.cancel()
        with self._listen_lock:
            if mine != self._listen_no:
                return {"ok": False, "cancelled": True}
            self._busy = True
            r = self._hear()
            if mine != self._listen_no:
                return {"ok": False, "cancelled": True}
        if r.get("ok") and r.get("text") and not r.get("cancelled"):
            if self._unsure(r):
                self._agent.say({"en": "Sorry, I did not hear that clearly. Please say it again, a little slowly.",
                                 "hi": "माफ़ करना, मैं ठीक से सुन नहीं पाई। एक बार फिर से, थोड़ा धीरे बोलो।"})
                r = dict(r, unsure=True)
            else:
                # The child's words go into the chat first, then her answer: never the other way round.
                self._js(f"Orb.said({json.dumps(r['text'], ensure_ascii=False)}, {json.dumps(bool(r.get('noisy')))})")
                r = dict(r, told=True)
                threading.Thread(target=self._agent.handle, args=(r["text"],), daemon=True).start()
        return r

    def _hear(self) -> dict:
        try:
            def partial(t):
                self._js(f"Orb.partial({json.dumps(t, ensure_ascii=False)})")
            lang = self._agent.lang
            return self._main._stt.listen(lang, None, 8.0, on_partial=partial, mode="agent",
                                          commands=self._commands(lang), on_heard=lambda: self._js("Orb.heard()"),
                                          on_open=lambda: self._js("Orb.opened()"))
        finally:
            self._busy = False  # also after an error: else the mic button stays dead

    def _unsure(self, r: dict) -> bool:
        """Whisper itself was unsure and the words mean nothing we know: asking again is better than
        sending a wrong question ("My bike got hit") to the AI."""
        if r.get("engine") != "whisper":
            return False
        conf = float(r.get("conf") or 1.0)
        if conf >= 0.5:
            return False
        if conf < 0.35:
            # Very unsure: one known word is not enough. "विश्वर्डर, माउस।" (conf 0.24, 18 Dec) was Whisper guessing
            # its own hint words in a quiet room, and Didi answered a question nobody asked.
            return True
        _, known = self._main._stt.vocab.fix(r["text"])
        return not known

    def _commands(self, lang: str) -> list[str]:
        """Short things a student says to the helper, so they are heard exactly (see STT.hear_commands)."""
        from .brain import W
        from ..qa import clean
        deva = lambda p: any("\u0900" <= c <= "\u097f" for c in p)  # noqa: E731
        extra = ["अगला शब्द", "कंप्यूटर शब्द", "लाइव टास्क", "काम जाँचो", "काम जांचो", "next word", "tech terms",
                 "live task", "check my work", "नोटपैड खोलो", "पेंट खोलो", "कैलकुलेटर खोलो", "open paint", "open calculator"]
        words = {clean(x).strip() for ws in W.values() for x in ws} | {clean(x).strip() for x in extra}
        words |= set(self._main._command_phrases(lang))
        return sorted(w for w in words if w and (deva(w) if lang == "hi" else not deva(w)))

    def send_text(self, text: str) -> str:
        threading.Thread(target=self._agent.handle, args=(str(text)[:200],), daemon=True).start()
        return "ok"

    def button(self, name: str) -> str:
        a, g = self._agent, self._agent.guide
        if name == "lessons":
            self._lessons()
            return "lessons"
        def run():
            if name == "tour":
                a.start_guide("desktop_tour")
            elif name == "what":
                a.explain_screen()
            elif name == "help":
                a.handle("what can you do")
            elif name == "lang":
                a.handle("english" if a.lang == "hi" else "hindi")
            elif name == "yes":
                a.handle("yes")
            elif name == "terms":
                a.start_tech_terms(0)
            elif name == "next_term":
                a.next_tech_term()
            elif name == "repeat_term":
                a.start_tech_terms(max(0, a.term_idx))
            elif name == "task":
                a.start_live_task()
            elif name == "check_task":
                a.verify_live_task()
            elif name == "task_guide":
                with a._lock:
                    a.task_guide()
            elif name == "stop_task":
                a.live_task = None
                self._push_ui({"mode": "idle"})
                if getattr(self._main, "_resume", None):  # the task was started from the lessons: go back there
                    self._lessons()
            elif name == "no":
                if not (a.pending and a.pending[0] == "mission"):  # after a Live Task, "no" = back to the lessons
                    a.pending = None
                a.handle("no")
            elif g and g.active:
                with a._lock:
                    {"repeat": g.repeat, "do": g.do_step, "next": g.confirm, "stop": lambda: g.stop(None)}.get(name, lambda: None)()
        if name in ("tour", "what", "help", "lang", "yes", "no", "terms", "next_term", "repeat_term", "task", "check_task", "task_guide", "stop_task") or (g and g.active):
            threading.Thread(target=run, daemon=True).start()
            return name
        return "none"

    def voice_said(self, text: str) -> None:
        """The helper window started speaking: the mic must not take these words for the child's."""
        self._main._stt.note_said(text)

    def voice_heard(self) -> None:
        self._main.voice_heard()

    def voice_log(self, msg: str) -> None:
        """The window's voice reports a problem (Swara would not load or play): one short line in pragya.log."""
        self._log(f"voice[helper]: {str(msg)[:300]}")

    def voice_start(self) -> None:
        """The helper started talking: the lessons window stops, so only one voice is heard."""
        self._main._js("window.PragyaVoice && PragyaVoice.stop()")

    def finish_listen(self) -> None:
        self._main._stt.finish()

    def cancel_listen(self) -> None:
        self._listen_no += 1  # also a tap whose mic is not open yet
        self._main._stt.cancel()

    def get_voice_prefs(self) -> dict:
        return self._main.get_voice_prefs()

    def set_voice_prefs(self, data: dict) -> dict:
        return self._main.set_voice_prefs(data)

    def quit(self) -> None:
        """Close Didi completely when the student clicks Close on the floating helper."""
        if self._win:
            try:
                self._win.destroy()
            except Exception:  # noqa: BLE001
                pass
        self._main._shutdown()

    def speak(self, text: str, lang: str, rate: float = 1.0) -> dict:
        return self._main._tts.synth(text, lang, float(rate))

    def open_mic_settings(self) -> bool:
        return self._main.open_mic_settings()

    def resize(self, expanded: bool) -> None:
        if not self._win or self._main._window is not None:
            return
        w, h = EXPANDED if expanded else COLLAPSED
        try:
            sw, sh = winos.screen_area(self._log)
            if not expanded:
                x = max(8, sw - w - 24)
                y = max(24, sh - h - 78)
            else:
                cur_x = self._win.x if self._win.x is not None else (sw - w - 20)
                cur_y = self._win.y if self._win.y is not None else (sh - h - 72)
                x = max(8, min(cur_x - (EXPANDED[0] - COLLAPSED[0]) if cur_x > sw - EXPANDED[0] else cur_x, sw - w - 20))
                y = max(24, min(cur_y - (EXPANDED[1] - COLLAPSED[1]) if cur_y > sh - EXPANDED[1] else cur_y, sh - h - 72))
            self._win.resize(w, h)
            self._win.move(x, y)
            # One shaping routine (winos.round_window), run on the window's own thread. The old extra timers
            # here could fire after a quick open-then-close and strip the circle: a black square around her.
            winos.reshape(self._win, self._log)
        except Exception as e:  # noqa: BLE001
            self._log(f"orb resize: {e}")

    def move_by(self, dx: int, dy: int) -> None:
        if not self._win:
            return
        try:
            sw, sh = winos.screen_area(self._log)
            w, h = self._win.width or COLLAPSED[0], self._win.height or COLLAPSED[1]
            nx = max(4, min((self._win.x or 0) + int(dx), sw - w - 4))
            ny = max(20, min((self._win.y or 0) + int(dy), sh - h - 4))
            self._win.move(nx, ny)
        except Exception:  # noqa: BLE001
            pass


def place_orb(collapsed: bool = False):
    """Bottom-right corner, just above the taskbar/dock."""
    try:
        sw, sh = winos.screen_area()
        w, h = COLLAPSED if collapsed else EXPANDED
        dx, dy = (24, 78) if collapsed else (20, 72)
        return max(8, sw - w - dx), max(24, sh - h - dy)
    except Exception:  # noqa: BLE001
        return None, None


def start_hotkey(orb: OrbApi, combo: str, log=print) -> bool:
    return winos.start_hotkey(combo, orb._activate, log)
