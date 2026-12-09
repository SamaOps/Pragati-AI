"""
Start Pragya. Fully offline.

  Pragati.exe                 floating Pragati helper on the desktop (Jarvis mode)
  Pragati.exe --with-lessons  floating helper + lessons window
  Pragati.exe --lessons-only  only the lessons window (no desktop helper)
  add --debug for developer tools
  Pragati.exe restarts itself after a crash (see guard.py); `python -m pragya --guard` does the same.
"""
from __future__ import annotations

import json
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import guard, paths
from .api import Api
from .store import open_store


def _start_local_server(ui_dir: Path, api: Api, orb_getter) -> int:
    """Serve ui/ and expose /api/* and /orb-api/* on 127.0.0.1 so WebView never depends on js_api timing."""

    class Handler(SimpleHTTPRequestHandler):
        def do_POST(self):
            if self.path.startswith("/orb-api/"):
                target, name = orb_getter(), self.path.removeprefix("/orb-api/").split("?")[0]
            elif self.path.startswith("/api/"):
                target, name = api, self.path.removeprefix("/api/").split("?")[0]
            else:
                return self.send_error(404)
            fn = getattr(target, name, None) if target is not None else None
            if name.startswith("_") or not callable(fn):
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

    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(ui_dir)))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, name="ui-http", daemon=True).start()
    return port


def main() -> None:
    if "--pilot-check" in sys.argv:
        from . import pilot_check

        return pilot_check.main(sys.argv[1:])
    data = paths.data_dir()
    logger = guard.setup_logging(data)
    guard.install_crash_logging(logger)
    log = logger.info
    argv = [a for a in sys.argv[1:] if a not in ("--guard", "--no-guard")]

    # The supervisor holds the one-copy lock; its child (the real app) skips the check.
    if not guard.is_child():
        lock = guard.SingleInstance(data)
        if not lock.ok:
            log("start refused: Pragati is already running")
            return
        if guard.want_supervisor(sys.argv[1:]):
            log(f"guard: supervising {argv}")
            sys.exit(guard.supervise(argv, logger))

    log(f"start {argv}; ui={paths.UI_DIR} models={paths.MODELS_DIR}")

    from .agent import winos

    winos.make_dpi_aware()
    import webview

    store = open_store(str(data))
    api = Api(store, log=log)
    agent_on = "--lessons-only" not in sys.argv
    open_lessons_at_start = ("--lessons-only" in sys.argv) or ("--with-lessons" in sys.argv)
    lessons_lock = threading.Lock()
    orb_ref = [None]
    port = _start_local_server(paths.UI_DIR, api, lambda: orb_ref[0])

    def open_lessons():
        """Create the lessons window, or bring it to the front if it is already open."""
        with lessons_lock:
            if orb and orb._win:
                try:
                    orb._win.hide()
                except Exception:  # noqa: BLE001
                    pass
            w = api._window
            if w is not None:
                try:
                    w.restore()
                    w.show()
                    w.on_top = True
                    w.on_top = False
                    return
                except Exception:  # noqa: BLE001
                    api._attach(None)
            w = webview.create_window(
                "Pragati AI", url=f"http://127.0.0.1:{port}/index.html", js_api=api,
                width=1280, height=800, min_size=(400, 300), background_color="#FFF7EC",
                text_select=False, zoomable=True,
            )
            api._attach(w)

            def closed():
                if api._window is w:
                    api._attach(None)
                if orb and orb._win:
                    try:
                        orb._win.show()
                    except Exception:  # noqa: BLE001
                        pass
                if not agent_on:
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
        from .agent.service import EXPANDED, OrbApi, place_orb, start_hotkey

        orb = OrbApi(api, open_lessons, log=log)
        orb_ref[0] = orb
        x, y = place_orb()
        orb_win = webview.create_window(
            "Pragati", url=f"http://127.0.0.1:{port}/orb.html", js_api=orb,
            width=EXPANDED[0], height=EXPANDED[1], min_size=(340, 118), x=x, y=y,
            frameless=True, easy_drag=False, on_top=True, resizable=True,
            background_color="#0F172A", text_select=False,
        )
        orb._attach(orb_win)
        orb_win.events.closed += lambda: api._shutdown()
        api._on_wake = orb._activate

    if open_lessons_at_start:
        open_lessons()

    def on_start():
        api._start_background()
        if orb is not None:
            start_hotkey(orb, api._cfg.get("hotkey", "ctrl+space"), log)
            if store.get_setting("wake_word") == "1":
                api.set_wake(True, "hi")

    webview.start(on_start, http_server=False, private_mode=True, debug="--debug" in sys.argv)
    api._shutdown()


def _maximize(w):
    try:
        w.maximize()
    except Exception:  # noqa: BLE001
        pass
