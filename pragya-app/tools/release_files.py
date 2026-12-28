"""Small updates: list a build's files with their checksums, and collect only what changed since older releases.

    python tools/release_files.py list    dist/Pragati  dist/files.json
    python tools/release_files.py patches old-lists     dist/Pragati  dist/patches
    python tools/release_files.py check   files.json    "%LOCALAPPDATA%/Programs/Pragati"

The full installer is over 200 MB, but between two versions usually only Pragati.exe and a few ui files change
(the Python runtime, speech libraries and voice files stay the same).
`patches`: old-lists holds one <version>.json (that release's files.json) per older release. For each one it makes
  dist/patches/<version>/src       the new and changed files: with these, that version becomes exactly this build
  dist/patches/<version>/base.txt  the files the laptop must already have ("size|path"); the patch installer checks them
and prints "<version> <MB>". A version for which a patch would not save much gets none (it takes the full installer).
`check`: is every file of a release on this laptop, unchanged? Used by the release's update test.
Models and pragya.config.json are never part of a build listing: they come from the pendrive.
"""
from __future__ import annotations

import hashlib
import json
import re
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


def diff(old: dict, root: Path, out: Path, new: dict | None = None) -> tuple[int, int]:
    """Copy new and changed files into `out`. Returns (patch bytes, full bytes). `new`: root's listing, if known."""
    new = (new or listing(root))["files"]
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


def compare(want: dict, have: dict) -> list[str]:
    """The files of `want` that are missing or different in `have` (extra files do not matter)."""
    return [rel for rel, (_, sha) in want["files"].items() if have["files"].get(rel, [None, None])[1] != sha]


def make_patches(lists: Path, root: Path, out: Path) -> list[tuple[str, float]]:
    """One patch folder per older release in `lists`. Returns (version, MB) of those worth having, newest first."""
    new = listing(root)
    if out.exists():
        shutil.rmtree(out)
    made = []
    olds = [p for p in lists.glob("*.json") if re.fullmatch(r"\d+(\.\d+)+", p.stem)]
    for p in sorted(olds, key=lambda p: [int(n) for n in p.stem.split(".")], reverse=True):
        old = json.loads(p.read_text(encoding="utf-8"))
        src = out / p.stem / "src"
        patch, full = diff(old, root, src, new)
        if not patch or patch >= WORTH_IT * full:
            shutil.rmtree(out / p.stem)
            continue
        added = listing(src)["files"]
        # That version's files with the patch on top must be this build, file for file.
        wrong = compare(new, {"files": {**old["files"], **added}})
        if wrong:
            raise SystemExit(f"patch {p.stem}: {len(wrong)} files would be wrong, e.g. {wrong[:3]}")
        base = [f"{size}|{rel}" for rel, (size, _) in new["files"].items() if rel not in added and rel.isascii()]
        (out / p.stem / "base.txt").write_text("\n".join(base) + "\n", encoding="ascii")
        made.append((p.stem, patch / 1e6))
    return made


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "list":
        Path(argv[2]).write_text(json.dumps(listing(Path(argv[1]))), encoding="utf-8")
        return 0
    if len(argv) == 4 and argv[0] == "patches":
        for version, mb in make_patches(Path(argv[1]), Path(argv[2]), Path(argv[3])):
            print(f"{version} {mb:.1f}")
        return 0
    if len(argv) == 3 and argv[0] == "check":
        want = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        wrong = compare(want, listing(Path(argv[2])))
        print(f"{len(want['files'])} files in the release, {len(wrong)} missing or different here {wrong[:10] or ''}")
        return 1 if wrong else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
