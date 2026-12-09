"""
Things Pragati can do on the real laptop, and checks that a student finished a real task.

Safety rule: only apps in APPS can be opened, and file checks only look inside the
student's own practice folder (Documents/Pragati/<name>). No other commands can run.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

IS_WIN = os.name == "nt"

# name -> (Windows command, window-title words, macOS app for development)
APPS = {
    "notepad": (["notepad.exe"], ["notepad"], "TextEdit"),
    "paint": (["mspaint.exe"], ["paint"], "Preview"),
    "calculator": (["calc.exe"], ["calculator"], "Calculator"),
    "browser": (["cmd", "/c", "start", "", "msedge"], ["edge", "chrome"], "Safari"),
}


def open_app(name: str) -> dict:
    if name not in APPS:
        return {"ok": False, "error": "not allowed"}
    cmd, _, mac_app = APPS[name]
    try:
        if IS_WIN:
            flags = 0x08000000  # CREATE_NO_WINDOW
            subprocess.Popen(cmd, creationflags=flags, close_fds=True)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-a", mac_app])
        else:
            return {"ok": False, "error": "unsupported OS"}
        return {"ok": True}
    except OSError as e:
        return {"ok": False, "error": str(e)}


def open_folder(folder: Path) -> dict:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if IS_WIN:
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        return {"ok": True, "path": str(folder)}
    except OSError as e:
        return {"ok": False, "error": str(e)}


# ------------------------------------------------------------------ window checks
def visible_window_titles() -> list[str]:
    """Titles of all visible top-level windows (Windows only)."""
    if not IS_WIN:
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    titles: list[str] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                titles.append(buf.value)
        return True

    user32.EnumWindows(proto(cb), 0)
    return titles


def app_is_open(name: str) -> bool:
    if name not in APPS:
        return False
    words = APPS[name][1]
    if IS_WIN:
        return any(any(w in t.lower() for w in words) for t in visible_window_titles())
    if sys.platform == "darwin":  # development only
        try:
            out = subprocess.run(["pgrep", "-x", APPS[name][2]], capture_output=True, timeout=2)
            return out.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False
    return False


# ------------------------------------------------------------------ file checks
def _inside(base: Path, rel: str) -> Path | None:
    p = (base / rel).resolve()
    try:
        p.relative_to(base.resolve())
    except ValueError:
        return None
    return p


def _find_case_insensitive(base: Path, rel: str) -> Path | None:
    """Students type 'my work' or 'Hello.TXT'; accept any capitalisation and extra spaces."""
    cur = base
    for part in Path(rel).parts:
        if not cur.is_dir():
            return None
        want = " ".join(part.lower().split())
        match = next((c for c in cur.iterdir() if " ".join(c.name.lower().split()) == want), None)
        if match is None and "." in want:  # 'hello' saved as 'hello.txt.txt' or without extension
            stem = want.rsplit(".", 1)[0]
            match = next((c for c in cur.iterdir() if c.is_file() and c.name.lower().startswith(stem + ".")), None)
        if match is None:
            return None
        cur = match
    return cur


def check(spec: dict, student_dir: Path) -> dict:
    """Run a lesson check. Returns {'ok': bool, 'detail': str}."""
    kind = spec.get("type")
    if kind == "app_open":
        ok = app_is_open(spec.get("app", ""))
        return {"ok": ok, "detail": "open" if ok else "not open yet"}
    if kind == "app_closed":
        ok = not app_is_open(spec.get("app", ""))
        return {"ok": ok, "detail": "closed" if ok else "still open"}
    if kind in ("folder_exists", "file_exists"):
        rel = spec.get("path", "")
        if _inside(student_dir, rel) is None:
            return {"ok": False, "detail": "outside student folder"}
        p = _find_case_insensitive(student_dir, rel)
        if p is None:
            return {"ok": False, "detail": "not found"}
        if kind == "folder_exists":
            return {"ok": p.is_dir(), "detail": str(p)}
        size = p.stat().st_size if p.is_file() else 0
        ok = p.is_file() and size >= int(spec.get("min_bytes", 1))
        return {"ok": ok, "detail": f"{p.name} {size} bytes"}
    if kind in ("renamed", "moved"):  # the new place has it and the old name is gone
        new = check({"type": "file_exists", "path": spec.get("path", "")}, student_dir)
        old = _find_case_insensitive(student_dir, spec.get("from", "")) if spec.get("from") else None
        if not new["ok"]:
            return {"ok": False, "detail": "not found"}
        return {"ok": old is None, "detail": "old one still there" if old else new["detail"]}
    return {"ok": False, "detail": f"unknown check {kind}"}
