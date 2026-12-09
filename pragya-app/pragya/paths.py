"""Where Pragati keeps its files. Works from source and from a PyInstaller build."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path


def app_root() -> Path:
    """Folder holding ui/, models/ and bin/ (next to the .exe when frozen)."""
    if getattr(sys, "frozen", False):
        bundled = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        # ui/ is bundled; models/ and bin/ sit beside the exe so they can be copied from USB.
        return bundled
    return Path(__file__).resolve().parent.parent


def install_dir() -> Path:
    """Folder of the installed exe (models and sidecars live here, not inside the bundle)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


UI_DIR = app_root() / "ui"
CONTENT_DIR = UI_DIR / "content"
MODELS_DIR = Path(os.environ.get("PRAGYA_MODELS", install_dir() / "models"))
BIN_DIR = Path(os.environ.get("PRAGYA_BIN", install_dir() / "bin"))


def data_dir() -> Path:
    """Per-machine data: database and logs. Never inside Program Files."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    # The hidden data folder keeps its first name ("Pragya") so earlier pilots keep their students.
    d = Path(os.environ.get("PRAGYA_DATA", base / "Pragya"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def documents_dir() -> Path:
    """The user's Documents folder (OneDrive-redirected Documents included on Windows)."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # CSIDL_PERSONAL = 5 (My Documents)
            ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)
            if buf.value:
                return Path(buf.value)
        except Exception:  # noqa: BLE001
            pass
    return Path.home() / "Documents"


def safe_folder_name(name: str) -> str:
    cleaned = re.sub(r"[^\w\- ]", "", name, flags=re.UNICODE).strip() or "Student"
    return cleaned[:30]


def student_folder(name: str, sid: str) -> Path:
    """Each student's practice folder: Documents/Pragati/<Name>-<id4>."""
    root = Path(os.environ.get("PRAGYA_WORK", documents_dir() / "Pragati"))
    old = documents_dir() / "Pragya"  # folder name before the rename: move students' work over once
    if "PRAGYA_WORK" not in os.environ and old.is_dir() and not root.exists():
        try:
            old.rename(root)
        except OSError:
            pass
    d = root / f"{safe_folder_name(name)}-{sid[:4]}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def launch_command(*args: str) -> str:
    """Command line that starts Pragati again (used for "start with Windows")."""
    if getattr(sys, "frozen", False):
        exe = f'"{sys.executable}"'
    else:
        pyw = Path(sys.executable).with_name("pythonw.exe")
        exe = f'"{pyw if pyw.exists() else sys.executable}" -m pragya'
    return " ".join([exe, *args])
