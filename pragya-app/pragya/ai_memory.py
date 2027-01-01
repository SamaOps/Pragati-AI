"""
Answers the AI gave to questions the answer bank does not cover, kept on the laptop.

- The same question again gets the same answer at once (no 5-10 s wait, no new wording each time).
- review() marks an answer wrong; then Pragati says "I don't know yet" to that question instead of
  asking the AI again. (The teacher screen no longer shows this list; the team can still use review().)
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from . import brand
from .qa import clean

# Small words that do not change what is asked ("what is bluetooth" = "bluetooth kya hai").
FILLER = {
    "what", "is", "a", "an", "the", "of", "to", "do", "does", "how", "why", "me", "tell", "about", "please",
    "kya", "hai", "hota", "hoti", "hote", "hain", "ka", "ki", "ke", "batao", "bataiye", "mujhe", "ye", "yeh",
    "क्या", "है", "होता", "होती", "होते", "हैं", "का", "की", "के", "बताओ", "बताइए", "मुझे", "यह", "ये", "को", "में",
}


def too_short(question: str) -> bool:
    """One or two words ("Ganesh.") are not a question: an AI answer to them is a guess, never kept or reused."""
    return len(clean(question).split()) <= 2 and len(key_of(question).split()) <= 1


def key_of(question: str) -> str:
    words = [w for w in clean(question).split() if w not in FILLER]
    return " ".join(sorted(set(words)))


class AiMemory:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        try:
            self.items: list[dict] = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.items = []
        # Answers saved for a lone word before this rule ("Ganesh." got a made-up story) are not used again.
        self.items = [it for it in self.items if not too_short(it.get("q", ""))]

    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def find(self, question: str, lang: str) -> dict | None:
        k = key_of(question)
        if not k or too_short(question):
            return None
        with self._lock:
            for it in self.items:
                if it["key"] == k and it["lang"] == lang:
                    it["asked"] = it.get("asked", 1) + 1
                    self._save()
                    return {**it, "a": brand.renew(it["a"])}
        return None

    def add(self, question: str, answer: str, lang: str, model: str = "") -> dict:
        if too_short(question):
            return {}
        with self._lock:
            it = {"id": f"a{int(time.time() * 1000)}", "q": question.strip()[:200], "key": key_of(question),
                  "lang": lang, "a": answer, "status": "new", "asked": 1, "model": model,
                  "t": time.strftime("%Y-%m-%d %H:%M")}
            self.items.append(it)
            self._save()
            return it

    def review(self, item_id: str, ok: bool) -> bool:
        with self._lock:
            for it in self.items:
                if it["id"] == item_id:
                    it["status"] = "ok" if ok else "bad"
                    self._save()
                    return True
        return False

    def to_check(self) -> list[dict]:
        """Newest first; unchecked before checked."""
        with self._lock:
            newest = sorted(self.items, key=lambda x: x["id"], reverse=True)
            return sorted(newest, key=lambda x: x["status"] != "new")
