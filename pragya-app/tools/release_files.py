"""Small updates: list a build's files with their checksums, and collect only what changed since the last release.

    python tools/release_files.py list  dist/Pragati  dist/files.json
    python tools/release_files.py diff  old-files.json  dist/Pragati  dist/patch-src

The full installer is ~250 MB, but between two versions usually only Pragati.exe and a few ui files change
(the Python runtime, speech libraries and voice files stay the same). The release builds a patch installer
from dist/patch-src, so a laptop one version behind downloads a few MB instead of the whole app.
`diff` prints the patch size in MB, or "full" when a patch would not save much (then none is built).
Models and pragya.config.json are never part of a build listing: they come from the pendrive.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

SKIP_TOP = {"models", "pragya.config.json", "updates"}
WORTH_IT = 0.6  # a patch must be under 60% of the full build, or the full installer is just as good


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def listing(root: Path) -> dict:
    files = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if p.is_file() and rel.parts[0] not in SKIP_TOP:
            files[rel.as_posix()] = [p.stat().st_size, _sha(p)]
    return {"files": files}


def diff(old: dict, root: Path, out: Path) -> tuple[int, int]:
    """Copy new and changed files into `out`. Returns (patch bytes, full bytes)."""
    new = listing(root)["files"]
    before = old.get("files", {})
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    patch = 0
    for rel, (size, sha) in new.items():
        if before.get(rel, [None, None])[1] != sha:
            dest = out / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / rel, dest)
            patch += size
    return patch, sum(v[0] for v in new.values())


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "list":
        Path(argv[2]).write_text(json.dumps(listing(Path(argv[1]))), encoding="utf-8")
        return 0
    if len(argv) == 4 and argv[0] == "diff":
        old = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        patch, full = diff(old, Path(argv[2]), Path(argv[3]))
        print(f"{patch / 1e6:.1f}" if full and patch < WORTH_IT * full else "full")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
