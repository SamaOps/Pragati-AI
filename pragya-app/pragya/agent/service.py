"""
Glue for the desktop agent: the floating orb window, the global hotkey, the wake word,
and the link to the lessons window. Methods of OrbApi are callable from ui/orb.html.
"""
from __future__ import annotations

import json
import os
import threading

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
        return self._main._helper.ask(question, lang, None, f"Windows desktop: {context}"[:80], on_think=on_think, scope=scope)

    def _lessons(self):
        threading.Thread(target=self._open_lessons, daemon=True).start()

    # ------------------------------------------------------------ hotkey / wake word
    def _activate(self):
        """Ctrl+Space or the wake word: talk to the lessons screen if it is in front, else to the orb."""
        fg = self._os.foreground()
        lw = self._main._window
        if lw and fg.get("title") == "Pragati AI" and fg.get("process") and self._os.real:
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
        return {"lang": self._agent.lang, "hotkey": self._main._cfg.get("hotkey", "ctrl+space"),
                "stt": self._main._stt.capabilities(), "tts": self._main._tts.capabilities(),
                "pointer": self._pointer.ok, "real_os": self._os.real, "intro": intro,
                "setup_problems": list(getattr(self._main, "_setup_problems", []) or [])}

    def listen(self) -> dict:
        if self._busy:
            self._main._stt.cancel()
            return {"ok": False}
        self._busy = True
        try:
            def partial(t):
                self._js(f"Orb.partial({json.dumps(t, ensure_ascii=False)})")
            lang = self._agent.lang
            r = self._main._stt.listen(lang, None, 8.0, on_partial=partial, mode="agent",
                                       commands=self._commands(lang))
        finally:
            self._stop_other = None
        self._busy = False
        self._events: list[tuple[str, object]] = []
        self._ev_lock = threading.Lock()
        if r.get("ok") and r.get("text"):
            if self._unsure(r):
                self._agent.say({"en": "Sorry, I did not hear that clearly. Please say it again, a little slowly.",
                                 "hi": "माफ़ करना, मैं ठीक से सुन नहीं पाई। एक बार फिर से, थोड़ा धीरे बोलो।"})
                r = dict(r, unsure=True)
            else:
                threading.Thread(target=self._agent.handle, args=(r["text"],), daemon=True).start()
        return r

    def _unsure(self, r: dict) -> bool:
        """Whisper itself was unsure and the words mean nothing we know: asking again is better than
        sending a wrong question ("My bike got hit") to the AI."""
        if r.get("engine") != "whisper" or float(r.get("conf") or 1.0) >= 0.5:
            return False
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
            elif name == "no":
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

    def voice_log(self, msg: str) -> None:
        """The window's voice reports a problem (Swara would not load or play): one short line in pragya.log."""
        self._log(f"voice[helper]: {str(msg)[:300]}")

    def voice_start(self) -> None:
        """The helper started talking: the lessons window stops, so only one voice is heard."""
        self._main._js("window.PragyaVoice && PragyaVoice.stop()")

    def speak(self, text: str, lang: str, rate: float = 1.0) -> dict:
        return self._main._tts.synth(text, lang, float(rate))

    def open_mic_settings(self) -> bool:
        return self._main.open_mic_settings()

    def resize(self, expanded: bool) -> None:
        if not self._win:
            return
        w, h = EXPANDED if expanded else COLLAPSED
        try:
            import webview

            scr = webview.screens[0]
            if not expanded:
                x = max(8, scr.width - w - 24)
                y = max(24, scr.height - h - 78)
            else:
                cur_x = self._win.x if self._win.x is not None else (scr.width - w - 20)
                cur_y = self._win.y if self._win.y is not None else (scr.height - h - 72)
                x = max(8, min(cur_x - (EXPANDED[0] - COLLAPSED[0]) if cur_x > scr.width - EXPANDED[0] else cur_x, scr.width - w - 20))
                y = max(24, min(cur_y - (EXPANDED[1] - COLLAPSED[1]) if cur_y > scr.height - EXPANDED[1] else cur_y, scr.height - h - 72))
            self._win.resize(w, h)
            self._win.move(x, y)
            _clip_orb_circle(self._win, not expanded)
            if os.name == "nt":
                # pywebview resizes asynchronously on the WinForms UI thread; re-apply after resize settles.
                for delay in (0.1, 0.3, 0.6):
                    threading.Timer(delay, _clip_orb_circle, args=(self._win, not expanded)).start()
        except Exception as e:  # noqa: BLE001
            self._log(f"orb resize: {e}")

    def move_by(self, dx: int, dy: int) -> None:
        if not self._win:
            return
        try:
            import webview

            scr = webview.screens[0]
            w, h = self._win.width or COLLAPSED[0], self._win.height or COLLAPSED[1]
            nx = max(4, min((self._win.x or 0) + int(dx), scr.width - w - 4))
            ny = max(20, min((self._win.y or 0) + int(dy), scr.height - h - 4))
            self._win.move(nx, ny)
            if self._win.width and self._win.width <= COLLAPSED[0] + 16:
                _clip_orb_circle(self._win, True)
        except Exception:  # noqa: BLE001
            pass


def _win_hwnd(win) -> int:
    import ctypes

    native = getattr(win, "native", None)
    if native is not None:
        h = getattr(native, "Handle", None)
        if h is not None:
            for attr in ("ToInt64", "ToInt32"):
                fn = getattr(h, attr, None)
                if callable(fn):
                    try:
                        val = int(fn())
                        if val:
                            return val
                    except Exception:  # noqa: BLE001
                        pass
            try:
                val = int(h)
                if val:
                    return val
            except Exception:  # noqa: BLE001
                pass
    return int(ctypes.windll.user32.FindWindowW(None, "Pragati") or 0)


def _clip_orb_circle(win, circle: bool) -> None:
    """On Windows, clip the collapsed 84x84 window to a native Win32 circle so no square backdrop shows."""
    if os.name != "nt" or not win:
        return
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = _win_hwnd(win)
        if not hwnd:
            return
        if not circle:
            ctypes.windll.user32.SetWindowRgn(hwnd, 0, True)
            return
        rect = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w = max(1, rect.right - rect.left)
        h = max(1, rect.bottom - rect.top)
        try:
            dpi = ctypes.windll.user32.GetDpiForWindow(hwnd) or 96
            target_w = int(round(COLLAPSED[0] * (dpi / 96.0)))
            target_h = int(round(COLLAPSED[1] * (dpi / 96.0)))
            if w > target_w + 12 or h > target_h + 12:
                w, h = target_w, target_h
        except Exception:  # noqa: BLE001
            pass
        rgn = ctypes.windll.gdi32.CreateEllipticRgn(2, 2, max(3, w - 2), max(3, h - 2))
        if rgn:
            ctypes.windll.user32.SetWindowRgn(hwnd, rgn, True)
    except Exception:  # noqa: BLE001
        pass


def place_orb():
    """Bottom-right corner, just above the taskbar/dock."""
    try:
        import webview

        scr = webview.screens[0]
        return max(8, scr.width - EXPANDED[0] - 20), max(24, scr.height - EXPANDED[1] - 72)
    except Exception:  # noqa: BLE001
        return None, None


def start_hotkey(orb: OrbApi, combo: str, log=print) -> bool:
    return winos.start_hotkey(combo, orb._activate, log)
