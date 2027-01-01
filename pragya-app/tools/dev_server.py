"""Preview server for developers: serves ui/ AND the real Pragati back end (voice, answers, database),
so a normal browser hears the same Kokoro voice and gets the same answers as the Windows app.

  python tools/dev_server.py            # http://127.0.0.1:8766/   (only this computer can open it)

The page calls POST /api/<method> with a JSON list of arguments; only public methods of pragya.api.Api
are allowed. Data goes to a separate dev folder (PRAGYA_DATA), never the laptops' real data.
"""
from __future__ import annotations

import os
import secrets
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PRAGYA_DATA", str(ROOT / ".devdata"))

from pragya import paths  # noqa: E402
from pragya.api import Api  # noqa: E402
from pragya.main import make_local_handler  # noqa: E402
from pragya.voicecache import VoiceCache  # noqa: E402
from pragya.store import open_store  # noqa: E402

API = Api(open_store(str(paths.data_dir())), log=lambda m: print("  ", m))
NOT_FOR_WEB = {"open_app", "open_student_folder", "check", "coach"}  # no real-laptop actions from a browser
TOKEN = secrets.token_urlsafe(24)


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    srv = None
    handler = make_local_handler(paths.UI_DIR, API, token=TOKEN, blocked=NOT_FOR_WEB,
                                 voice_cache=VoiceCache(paths.data_dir() / "voice-cache"))
    for p in range(port, port + 10):
        try:
            srv = ReusableThreadingHTTPServer(("127.0.0.1", p), handler)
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
