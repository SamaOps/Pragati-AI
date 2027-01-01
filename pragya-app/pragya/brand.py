"""Didi's name. It is written once, in ui/js/brand.js; this module reads it for the Python side."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import paths


def _read() -> dict:
    try:
        return json.loads((paths.UI_DIR / "js" / "brand.js").read_text(encoding="utf-8").split("/*brand*/")[1])
    except (OSError, ValueError, IndexError):
        return {}


_D = _read()
EN: str = _D.get("en") or "Didi"
HI: str = _D.get("hi") or "दीदी"
OLD: list[str] = list(_D.get("old") or [])
# All the names she answers to, lower case: today's name, how it may be misheard, and her earlier names.
CALLS: list[str] = list(dict.fromkeys(n.lower() for n in [EN, HI, *(_D.get("heard") or []), *OLD]))
_OLD_RX = re.compile(r"(?<!\w)(" + "|".join(re.escape(n) for n in sorted(OLD, key=len, reverse=True)) + r")(?!\w)", re.I) if OLD else None


def fill(text: str) -> str:
    return text.replace("{didi_en}", EN).replace("{didi_hi}", HI)


def load(path: Path | str) -> dict:
    """A content file (ui/content/*.json) with her name in it."""
    return json.loads(fill(Path(path).read_text(encoding="utf-8")))


def renew(text):
    """An answer saved earlier, or sent by the server, may still use an old name: show today's name instead.
    Takes a text or {"en": ..., "hi": ...}. What is saved is not changed."""
    if isinstance(text, dict):
        return {k: renew(v) for k, v in text.items()}
    if not isinstance(text, str) or _OLD_RX is None:
        return text
    return _OLD_RX.sub(lambda m: HI if re.search(r"[\u0900-\u097F]", m.group(1)) else EN, text)
