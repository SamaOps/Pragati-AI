"""
Start Pragya. Fully offline.

  Pragati.exe                 floating Pragati helper on the desktop (Jarvis mode)
  Pragati.exe --with-lessons  floating helper + lessons window
  Pragati.exe --lessons-only  only the lessons window (no desktop helper)
  Pragati.exe --update-now    install the newest release now (silent), then exit
  add --debug for developer tools
  Pragati.exe restarts itself after a crash (see guard.py); `python -m pragya --guard` does the same.
"""
from __future__ import annotations

import hmac
import json
import os
import secrets
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import brand, guard, paths
from .api import Api
from .store import open_store
from .voicecache import MAX_SOUND, VoiceCache


def make_local_handler(ui_dir: Path, api: Api, orb_getter=None, token: str = "", blocked: set[str] | None = None,
                       voice_cache: VoiceCache | None = None):
    """HTTP handler serving ui/ and token-protected /api/* and /orb-api/* on 127.0.0.1 only."""
    blocked_names = blocked or set()

    class Handler(SimpleHTTPRequestHandler):
        extensions_map = {
            **SimpleHTTPRequestHandler.extensions_map,
            ".js": "application/javascript; charset=utf-8",
            ".mjs": "application/javascript; charset=utf-8",
            ".wasm": "application/wasm",
            ".json": "application/json; charset=utf-8",
            ".onnx": "application/octet-stream",
            ".data": "application/octet-stream",
        }

        def _local_host(self) -> bool:
            host = (self.headers.get("Host") or "").split(":")[0].lower()
            return host in ("127.0.0.1", "localhost", "")

        def _voice_get(self, key: str):
            data = voice_cache.get(key) if voice_cache else None
            self.send_response(200 if data else 204)  # 204: not said before (a 404 would look like an error)
            if data:
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if data:
                self.wfile.write(data)

        def _voice_put(self, key: str):
            size = int(self.headers.get("Content-Length") or 0)
            if not voice_cache or not 0 < size <= MAX_SOUND:
                self.close_connection = True
                return self.send_error(413 if voice_cache else 404)
            ok = voice_cache.put(key, self.rfile.read(size))
            self.send_response(204 if ok else 400)
            self.end_headers()

        def do_GET(self):
            if not self._local_host():
                return self.send_error(403)
            clean_path = self.path.split("?")[0].split("#")[0]
            if clean_path.startswith("/voice-cache/"):
                return self._voice_get(clean_path.removeprefix("/voice-cache/"))
            if clean_path == "/":
                clean_path = "/index.html"
            if clean_path.endswith(".html") and token:
                target_file = (Path(ui_dir) / clean_path.lstrip("/")).resolve()
                if str(target_file).startswith(str(Path(ui_dir).resolve())) and target_file.is_file():
                    html = target_file.read_text(encoding="utf-8")
                    meta = f'<meta name="pragya-token" content="{token}">'
                    if "<head>" in html:
                        html = html.replace("<head>", f"<head>\n{meta}", 1)
                    else:
                        html = meta + html
                    body = html.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
            # Scripts, styles and content: always ask again (a local check, answered "not modified" in
            # microseconds), so after an update a laptop never runs yesterday's screens from its cache.
            # Big voice and model files keep normal caching.
            self._revalidate = clean_path.endswith((".js", ".mjs", ".css", ".json", ".html"))
            return super().do_GET()

        def end_headers(self):
            if getattr(self, "_revalidate", False):
                self.send_header("Cache-Control", "no-cache")
                self._revalidate = False
            # Everything comes from this laptop. Saying so lets the voice engine use several processor cores
            # (swaraVoice.js voiceThreads): her first word comes about twice as soon.
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
            super().end_headers()

        def do_POST(self):
            if not self._local_host():
                return self.send_error(403)
            if token and not hmac.compare_digest(self.headers.get("X-Pragati-Token") or "", token):
                return self.send_error(403, "missing or invalid token")
            if self.path.startswith("/voice-cache/"):
                return self._voice_put(self.path.removeprefix("/voice-cache/"))
            if self.path.startswith("/orb-api/") and orb_getter is not None:
                target, name = orb_getter(), self.path.removeprefix("/orb-api/").split("?")[0]
            elif self.path.startswith("/api/"):
                target, name = api, self.path.removeprefix("/api/").split("?")[0]
            else:
                return self.send_error(404)
            fn = getattr(target, name, None) if target is not None else None
            if name.startswith("_") or name in blocked_names or not callable(fn):
                return self.send_error(404)
            try:
                args = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"[]")
                body = json.dumps(fn(*args), ensure_ascii=False, default=str).encode()
                self.send_response(200)
            except Exception as e:  # noqa: BLE001
                body = json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}).encode()
                self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            pass

    return partial(Handler, directory=str(ui_dir))


def _start_local_server(ui_dir: Path, api: Api, orb_getter) -> int:
    """Serve ui/ and expose token-protected /api/* and /orb-api/* on 127.0.0.1."""
    token = secrets.token_urlsafe(24)
    handler = make_local_handler(ui_dir, api, orb_getter=orb_getter, token=token,
                                 voice_cache=VoiceCache(paths.data_dir() / "voice-cache"))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, name="ui-http", daemon=True).start()
    return port


def update_now() -> int:
    """`Pragati.exe --update-now`: check for an update and install it silently now (for IT staff and CI).
    Writes update.json in the data folder (the windowed exe has no console). 0 = installing or up to date."""
    from . import __version__
    from .tts import load_config
    from .updater import AutoUpdater

    data = paths.data_dir()
    logger = guard.setup_logging(data)
    cfg = load_config(paths.install_dir() / "pragya.config.json")
    state = AutoUpdater(paths.install_dir(), paths.UI_DIR, cfg, log=logger.info).check_and_apply(launch_installer=True)
    state["running_version"] = __version__
    logger.info(f"update-now: {state}")
    (data / "update.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    return 0 if state.get("status") in ("up_to_date", "installer_launched", "updated") else 1


def _autostart_allowed(data) -> bool:
    """Did a teacher turn on 'Start with Windows'? Only then may a login start open Didi."""
    try:
        st = open_store(str(data))
        try:
            return st.get_setting("autostart_explicit") == "1"
        finally:
            st.close()
    except Exception:  # noqa: BLE001
        return False


def _skip_login_start(log) -> None:
    """Windows started us at login but nobody asked for that: clear the old Run entry and stay closed."""
    try:
        from .agent import winos

        winos.set_autostart(False, "")
    except Exception:  # noqa: BLE001
        pass
    log("startup skipped: Didi opens only when the student launches it (or teacher enables Start with Windows)")


def main() -> None:
    if "--pilot-check" in sys.argv:
        from . import pilot_check

        return pilot_check.main(sys.argv[1:])
    if "--update-now" in sys.argv:
        return sys.exit(update_now())
    data = paths.data_dir()
    logger = guard.setup_logging(data)
    guard.install_crash_logging(logger)
    log = logger.info
    argv = [a for a in sys.argv[1:] if a not in ("--guard", "--no-guard")]

    # The supervisor holds the one-copy lock; its child (the real app) skips the check.
    if "--startup" in sys.argv and not guard.is_child() and not _autostart_allowed(data):
        return _skip_login_start(log)

    if not guard.is_child():
        lock = guard.SingleInstance(data)
        if not lock.ok:
            log("start refused: Pragati is already running")
            if sys.stderr:  # started from a terminal: say why nothing opens
                print(f"{brand.EN} is already running (look for her on the desktop, or end Pragati.exe in "
                      "Task Manager), so this copy was not started.", file=sys.stderr)
            return
        if getattr(sys, "frozen", False) and "--no-update" not in sys.argv:
            from .updater import install_staged_at_start

            try:
                if install_staged_at_start(paths.install_dir(), log):
                    return  # the installer replaces the app, then starts it again
            except Exception as e:  # noqa: BLE001  never let an update stop the app from starting
                log(f"updater: start install skipped: {e}")
        if guard.want_supervisor(sys.argv[1:]):
            log(f"guard: supervising {argv}")
            sys.exit(guard.supervise(argv, logger))

    log(f"start {argv}; ui={paths.UI_DIR} models={paths.MODELS_DIR}")

    from .agent import winos

    winos.make_dpi_aware()
    if os.name == "nt":
        os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--autoplay-policy=no-user-gesture-required")
    import webview

    store = open_store(str(data))
    if "--startup" in sys.argv and store.get_setting("autostart_explicit") != "1":
        # Open only when the student chooses to learn: clear any legacy Run key and exit quietly.
        _skip_login_start(log)
        store.close()
        return
    api = Api(store, log=log)
    # Windows started her at login, or she came back after a crash: small and silent until the child taps her.
    api._quiet_start = "--startup" in sys.argv or guard.QUIET_RESTART in sys.argv
    agent_on = "--lessons-only" not in sys.argv
    open_lessons_at_start = ("--lessons-only" in sys.argv)
    lessons_lock = threading.Lock()
    orb_ref = [None]
    port = _start_local_server(paths.UI_DIR, api, lambda: orb_ref[0])

    def open_lessons():
        """Create the lessons window, or bring it to the front if it is already open."""
        with lessons_lock:
            w = api._window
            if w is not None:
                try:
                    w.restore()
                    w.show()
                    w.on_top = True
                    w.on_top = False
                    if orb and orb._win:
                        orb._js("window.PragyaVoice && PragyaVoice.stop()")
                        orb._win.hide()
                    return
                except Exception:  # noqa: BLE001
                    api._attach(None)
            w = webview.create_window(
                brand.EN, url=f"http://127.0.0.1:{port}/index.html", js_api=api,
                width=1280, height=800, min_size=(400, 300), background_color="#FFF7EC",
                text_select=False, zoomable=True,
            )
            api._attach(w)
            if orb and orb._win:
                try:
                    orb._js("window.PragyaVoice && PragyaVoice.stop()")
                    orb._win.hide()
                except Exception:  # noqa: BLE001
                    pass

            def closed():
                if api._window is w:
                    api._attach(None)
                if getattr(api, "_switching_to_orb", False) and orb and orb._win:
                    api._switching_to_orb = False
                    try:
                        orb._win.restore()
                        orb._win.show()
                        orb._js("window.Orb && Orb.expand && Orb.expand(true)")
                    except Exception:  # noqa: BLE001
                        pass
                    return
                # Student closed the main window: exit completely so nothing stays running in the background.
                if orb and orb._win:
                    try:
                        orb._win.destroy()
                    except Exception:  # noqa: BLE001
                        pass
                api._shutdown()

            w.events.closed += closed
            w.events.shown += lambda: _maximize(w)

    def exit_to_orb():
        w = api._window
        if w is not None:
            try:
                w.destroy()
            except Exception:  # noqa: BLE001
                pass

    api._exit_to_orb = exit_to_orb

    orb = None
    if agent_on:
        from .agent.service import COLLAPSED, EXPANDED, OrbApi, place_orb, start_hotkey

        orb = OrbApi(api, open_lessons, log=log)
        orb_ref[0] = orb
        w0, h0 = COLLAPSED if api._quiet_start else EXPANDED
        x, y = place_orb(collapsed=api._quiet_start)
        orb_win = webview.create_window(
            "Pragati", url=f"http://127.0.0.1:{port}/orb.html", js_api=orb,
            width=w0, height=h0, min_size=(84, 84), x=x, y=y,
            frameless=True, easy_drag=False, on_top=True, resizable=True,
            transparent=True, text_select=False, hidden=open_lessons_at_start,
        )
        orb._attach(orb_win)
        # Windows: no see-through windows with WebView2, so cut the window to the round bubble / rounded card
        def _on_orb_shown():
            winos.round_window(orb_win, log=log)
            if api._window is not None:
                try:
                    orb_win.hide()
                except Exception:  # noqa: BLE001
                    pass

        orb_win.events.shown += _on_orb_shown
        orb_win.events.closed += lambda: api._shutdown()
        api._on_wake = orb._activate

    if open_lessons_at_start:
        open_lessons()

    def on_start():
        api._start_background()
        if orb is not None:
            start_hotkey(orb, api._cfg.get("hotkey", "ctrl+space"), log)
            orb.watch_fullscreen()
            if store.get_setting("wake_word") == "1":
                api.set_wake(True, "hi")

    webview.start(on_start, http_server=False, private_mode=True, debug="--debug" in sys.argv, icon=_source_icon(log))
    api._shutdown()


def _source_icon(log=print) -> str | None:
    """Started from source, Windows shows Python's logo in the taskbar. Give the windows Didi's own icon, and an id
    of their own so they are not grouped under Python. The installed Pragati.exe already carries the icon."""
    ico = paths.app_root() / "tools" / "installer" / "computer_didi.ico"
    if os.name != "nt" or getattr(sys, "frozen", False) or not ico.is_file():
        return None
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NavGurukul.SamaDidi.Source")
    except Exception as e:  # noqa: BLE001 - only the look; never stops the app
        log(f"taskbar icon: {e}")
    return str(ico)


def _maximize(w):
    try:
        w.restore()
        w.show()
        w.maximize()
        w.on_top = True

        def _drop_top():
            try:
                w.on_top = False
            except Exception:  # noqa: BLE001
                pass

        threading.Timer(0.2, _drop_top).start()
    except Exception:  # noqa: BLE001
        pass
