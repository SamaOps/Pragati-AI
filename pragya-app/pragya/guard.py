"""
Keeps Pragati running on an unattended school laptop.

- Log file that never grows past ~6 MB (3 files of 2 MB), with every crash written into it.
- Only one Pragati at a time: two copies would fight over the microphone.
- A small supervisor restarts Pragati if it crashes (at most 3 times in 10 minutes, so a
  broken install does not loop forever). Closing Pragati normally does not restart it.
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

CHILD_ENV = "PRAGATI_CHILD"
MAX_RESTARTS, WINDOW_S = 3, 600


def setup_logging(data_dir: Path) -> logging.Logger:
    h = logging.handlers.RotatingFileHandler(
        str(Path(data_dir) / "pragya.log"), maxBytes=2_000_000, backupCount=2, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [h]
    root.setLevel(logging.INFO)
    return logging.getLogger("pragya")


def install_crash_logging(log: logging.Logger) -> None:
    """Any uncaught error, in any thread, goes into the log with its full traceback."""
    def on_main(exc_type, exc, tb):
        log.critical("CRASH", exc_info=(exc_type, exc, tb))
        logging.shutdown()

    def on_thread(args):
        if args.exc_type is SystemExit:
            return
        log.error(f"thread {args.thread.name if args.thread else '?'} failed",
                  exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = on_main
    threading.excepthook = on_thread


class SingleInstance:
    """Held for the life of the process. `ok` is False if another Pragati already holds it."""

    def __init__(self, data_dir: Path, name: str = "PragatiAI"):
        self.ok = True
        self._h = None
        if os.name == "nt":
            import ctypes

            k = ctypes.windll.kernel32
            self._h = k.CreateMutexW(None, False, f"Local\\{name}")
            self.ok = k.GetLastError() != 183  # ERROR_ALREADY_EXISTS
        else:
            import fcntl

            self._h = open(Path(data_dir) / f".{name}.lock", "w")  # noqa: SIM115 - kept open on purpose
            try:
                fcntl.flock(self._h, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                self.ok = False


QUIET_RESTART = "--quiet-restart"  # after a crash: come back as the small silent circle, not talking


def _child_cmd(argv: list[str]) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, *argv]
    return [sys.executable, "-m", "pragya", *argv]


def supervise(argv: list[str], log: logging.Logger, sleep=time.sleep, run=subprocess.call) -> int:
    """Run Pragati in a child process; restart it after a crash. Returns the last exit code."""
    env = dict(os.environ, **{CHILD_ENV: "1"})
    crashes: list[float] = []
    while True:
        code = run(_child_cmd(argv if not crashes else [*argv, QUIET_RESTART]), env=env)
        if code == 0:
            return 0
        now = time.time()
        crashes = [t for t in crashes if now - t < WINDOW_S] + [now]
        log.error(f"guard: Pragati stopped with code {code} ({len(crashes)} crash(es) in 10 min)")
        if len(crashes) > MAX_RESTARTS:
            log.error("guard: too many crashes, not restarting. Send pragya.log to the team.")
            return code
        sleep(2)


def is_child() -> bool:
    return os.environ.get(CHILD_ENV) == "1"


def want_supervisor(argv: list[str]) -> bool:
    """The installed app (Pragati.exe) is supervised; `python -m pragya` only with --guard."""
    if is_child() or "--no-guard" in argv or "--debug" in argv:
        return False
    return getattr(sys, "frozen", False) or "--guard" in argv
