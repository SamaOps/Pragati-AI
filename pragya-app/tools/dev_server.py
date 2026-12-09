"""Preview server for developers: serves ui/ AND the real Pragati back end (voice, answers, database),
so a normal browser hears the same Kokoro voice and gets the same answers as the Windows app.

  python tools/dev_server.py            # http://127.0.0.1:8766/   (only this computer can open it)

The page calls POST /api/<method> with a JSON list of arguments; only public methods of pragya.api.Api
are allowed. Data goes to a separate dev folder (PRAGYA_DATA), never the laptops' real data.
"""
from __future__ import annotations

import json
import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PRAGYA_DATA", str(ROOT / ".devdata"))

from pragya import paths  # noqa: E402
from pragya.api import Api  # noqa: E402
from pragya.store import open_store  # noqa: E402

API = Api(open_store(str(paths.data_dir())), log=lambda m: print("  ", m))
NOT_FOR_WEB = {"open_app", "open_student_folder", "check", "coach"}  # no real-laptop actions from a browser


class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):
        name = self.path.removeprefix("/api/").split("?")[0]
        fn = getattr(API, name, None)
        if not self.path.startswith("/api/") or name.startswith("_") or name in NOT_FOR_WEB or not callable(fn):
            return self.send_error(404)
        try:
            args = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"[]")
            body = json.dumps(fn(*args), ensure_ascii=False, default=str).encode()
            self.send_response(200)
        except Exception as e:  # noqa: BLE001 - show the error to the developer
            body = json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}).encode()
            self.send_response(500)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        line = fmt % args
        if "/api/" in line or " 404" in line or "code 4" in line or "code 5" in line:
            sys.stderr.write("  " + line + "\n")


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    srv = None
    for p in range(port, port + 10):
        try:
            srv = ReusableThreadingHTTPServer(("127.0.0.1", p), partial(Handler, directory=str(paths.UI_DIR)))
            port = p
            break
        except OSError:
            if len(sys.argv) > 1:
                raise
    if srv is None:
        raise RuntimeError(f"No free port found in range {port}..{port + 9}")
    API._start_background()
    print(f"Pragati preview on http://127.0.0.1:{port}/  (voice: {API._tts.capabilities()['voice_id']})")
    srv.serve_forever()


if __name__ == "__main__":
    main()
