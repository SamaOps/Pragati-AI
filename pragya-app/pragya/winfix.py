"""Setup problems that only show up on real school laptops, found early and explained in plain words.

- Files copied from a Mac to a pendrive bring hidden "._name" and ".DS_Store" files: never take them for models.
- A models folder copied from a pendrive can be incomplete (stick pulled out early, disk full): models/manifest.json
  (written at build time by tools/models_manifest.py) lists every file and its size, so a short or missing
  file is named in pragya.log and in the pilot check instead of "her voice does not work".
- Files downloaded with a browser carry Windows' "downloaded from the internet" mark (Zone.Identifier), which
  makes SmartScreen and Smart App Control stop them: Pragati removes the mark from its own folder once per version.
- Smart App Control (new Windows 11 laptops) blocks programs that are not code-signed: the pilot check says so.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable, Iterable

MANIFEST = "manifest.json"


def is_junk(path: Path) -> bool:
    """macOS leftovers on a pendrive (._model.gguf, .DS_Store) and other hidden files."""
    return path.name.startswith(".") or path.name.lower() in ("thumbs.db", "desktop.ini")


def visible(paths: Iterable[Path]) -> list[Path]:
    return [p for p in paths if not is_junk(p)]


def write_manifest(models_dir: Path) -> dict:
    """{relative path: size in bytes} for every real file under models/ (run on the build machine)."""
    files = {}
    for p in sorted(models_dir.rglob("*")):
        if p.is_file() and not any(is_junk(Path(part)) for part in p.relative_to(models_dir).parts) and p.name != MANIFEST:
            files[p.relative_to(models_dir).as_posix()] = p.stat().st_size
    data = {"_comment": "Written by tools/models_manifest.py. Pragati checks the copied models against it.", "files": files}
    (models_dir / MANIFEST).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return data


def spare_whispers(models_dir: Path) -> list[str]:
    """Whisper models in the list that were not copied at all, while another one is complete: Pragati listens
    with that one (only speed differs), so this is a note for the team, not a warning for the classroom."""
    try:
        want = json.loads((models_dir / MANIFEST).read_text(encoding="utf-8")).get("files", {})
    except (OSError, ValueError):
        return []
    sets: dict[str, list[bool | None]] = {}  # folder -> per file: True complete, False half-copied, None missing
    for rel, size in want.items():
        parts = rel.split("/")
        if len(parts) > 2 and parts[0] == "stt" and parts[1].startswith("whisper-"):
            p = models_dir / rel
            sets.setdefault("/".join(parts[:2]), []).append(p.stat().st_size == size if p.is_file() else None)
    if not any(all(s) for s in sets.values()):
        return []
    return [d for d, s in sets.items() if all(x is None for x in s)]


def check_models(models_dir: Path, ignore: list[str] | tuple = ()) -> list[str]:
    """Problems with the copied models, in plain words ([] when all is well or there is no manifest).
    `ignore`: folders to leave out, e.g. spare_whispers()."""
    m = models_dir / MANIFEST
    if not m.is_file():
        return []
    try:
        want = json.loads(m.read_text(encoding="utf-8")).get("files", {})
    except (OSError, ValueError):
        return ["models/manifest.json is damaged: copy the models folder again"]
    missing, short = [], []
    for rel, size in want.items():
        if any(rel.startswith(d + "/") for d in ignore):
            continue
        p = models_dir / rel
        if not p.is_file():
            missing.append(rel)
        elif p.stat().st_size != size:
            short.append(f"{rel} ({p.stat().st_size // 1_000_000} of {size // 1_000_000} MB)")
    out = []
    if missing:
        out.append(f"{len(missing)} model file(s) missing, e.g. {', '.join(missing[:3])}: copy the models folder again")
    if short:
        out.append(f"{len(short)} model file(s) only partly copied, e.g. {', '.join(short[:3])}: copy the models folder again")
    return out


def unblock_tree(root: Path, data_dir: Path, version: str, log: Callable[[str], None] = print) -> int:
    """Windows: remove the "downloaded from the internet" mark from Pragati's own files, once per version."""
    if os.name != "nt":
        return 0
    marker = data_dir / f"unblocked-{version}"
    if marker.exists():
        return 0
    n = 0
    for p in root.rglob("*"):
        try:
            if p.is_file():
                os.remove(str(p) + ":Zone.Identifier")
                n += 1
        except OSError:  # no mark on this file (the usual case), or no permission
            pass
    try:
        marker.write_text("ok", encoding="utf-8")
    except OSError:
        pass
    if n:
        log(f"setup: removed the internet-download mark from {n} file(s)")
    return n


def smart_app_control() -> str | None:
    """'on', 'evaluation' or 'off' on Windows 11; None where it does not exist."""
    if os.name != "nt":
        return None
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\CI\Policy") as k:
            v = winreg.QueryValueEx(k, "VerifiedAndReputablePolicyState")[0]
        return {0: "off", 1: "on", 2: "evaluation"}.get(int(v))
    except (OSError, ValueError):
        return None


def dll_hint(err: object) -> str:
    """What to do when a Windows library will not load: usually the Visual C++ runtime is not installed
    (the installed app brings its own copy; running from source needs it on the laptop)."""
    text = str(err).lower()
    if "dll load failed" in text or "or one of its dependencies" in text:
        return " Install the Microsoft Visual C++ runtime (x64): https://aka.ms/vs/17/release/vc_redist.x64.exe"
    return ""


def can_write(folder: Path) -> bool:
    """False when Windows Security's "Controlled folder access" (or a school policy) blocks writing here."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".pragati-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def startup_check(install_dir: Path, models_dir: Path, data_dir: Path, version: str, log: Callable[[str], None]) -> list[str]:
    """Runs in the background at start: check the models (milliseconds, so the windows get the answer), then
    unblock our files. Returns problems for the UI."""
    problems = check_models(models_dir)
    for p in problems:
        log(f"setup problem: {p}")
    try:
        unblock_tree(install_dir, data_dir, version, log)
    except Exception as e:  # noqa: BLE001 - never stop the app over this
        log(f"setup: unblock skipped: {e}")
    return problems
