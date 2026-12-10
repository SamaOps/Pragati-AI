"""Pragati AI: offline, voice-first digital-literacy companion for school laptops."""
from __future__ import annotations


def _from_git() -> str:
    """Running from source: the newest release tag (v0.1.2 -> "0.1.2"). Installed builds use _stamp.py instead."""
    import subprocess
    from pathlib import Path

    try:
        out = subprocess.run(["git", "tag", "--merged", "HEAD", "--sort=-v:refname", "--list", "v[0-9]*"],
                             cwd=Path(__file__).resolve().parent, capture_output=True, text=True, timeout=3)
        tag = (out.stdout.split() or [""])[0].lstrip("vV")
        return tag if out.returncode == 0 and tag[:1].isdigit() else "0.0.0"
    except (OSError, subprocess.SubprocessError):
        return "0.0.0"


try:  # an installed build: tools/build_windows.ps1 writes the release number into _stamp.py
    from ._stamp import VERSION as __version__
except ImportError:
    __version__ = _from_git()


def display_version(v: str | None = None) -> str:
    """How people see it: "v0.1.2" (only numbers, no "-pilot" or other labels)."""
    nums = []
    for part in str(v or __version__).lstrip("vV").replace("-", ".").split("."):
        if not part.isdigit():
            break
        nums.append(str(int(part)))
    while len(nums) < 3:
        nums.append("0")
    return "v" + ".".join(nums[:3])
