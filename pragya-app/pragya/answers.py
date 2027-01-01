"""
Didi learns from the children's own questions, the safe way:

1. A question the answer bank could not answer is queued for Sama's server (sync kind "question"):
   only the words of the question (the child's name and any phone-like numbers removed), the language, the
   class, and the AI's reply if there was one. No name, no student id, no audio.
2. On the server the team groups the same questions, writes or corrects the answer, and approves it.
3. Every laptop downloads the approved answers when it syncs (approved_answers.json). From then on that
   question gets the checked answer instantly, offline, on every laptop.

Matching is forgiving, like the answer bank: spelling is folded the same way (speech recognition writes
words in many ways) and filler words are ignored, so "bluetooth kya hota hai" finds "what is bluetooth".
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from . import brand
from .ai_memory import FILLER
from .qa import clean, fold

_FOLDED_FILLER = {fold(w).strip() for w in FILLER} | FILLER
MIN_OVERLAP = 0.75  # share of the question's real words that a saved question must also have


def words_of(text: str) -> list[str]:
    """The real words of a question, spelling folded, filler dropped, in order."""
    return [w for w in fold(text).split() if w not in _FOLDED_FILLER]


def question_key(text: str) -> str:
    """Same question, same key: folded real words, sorted (the server groups by this)."""
    return " ".join(sorted(set(words_of(text))))[:200]


def scrub(text: str, name: str = "", limit: int = 200) -> str:
    """What may leave the laptop: the question without the child's name or numbers that could be a phone."""
    s = " ".join(str(text or "").split())[:limit]
    for part in (name or "").split():
        if len(part) >= 2:
            s = re.sub(rf"(?i)(?<!\w){re.escape(part)}(?!\w)", "", s)
    s = re.sub(r"\d[\d\s-]{5,}\d", "", s)
    s = re.sub(r"\S+@\S+", "", s)
    return " ".join(s.split())


class ApprovedAnswers:
    """Answers the team approved on the server, kept on the laptop (works offline)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self.version = ""
        self.items: list[dict] = []
        self._index: list[tuple[set[str], str, dict]] = []
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        self._set(data)

    def _set(self, data: dict) -> None:
        items = [it for it in (data.get("items") or []) if isinstance(it, dict) and isinstance(it.get("a"), dict)]
        index = []
        for it in items:
            for q in [it.get("key", "")] + list(it.get("q") or []):
                ws = set(words_of(q)) if q else set()
                if ws:
                    index.append((ws, " ".join(sorted(ws)), it))
        with self._lock:
            self.version = str(data.get("version") or "")
            self.items = items
            self._index = index

    def save(self, data: dict) -> int:
        """Store a download from the server (all approved answers) and use it at once."""
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)
        self._set(data)
        return len(self.items)

    def match(self, question: str) -> dict | None:
        ws = set(words_of(question))
        if not ws:
            return None
        key = " ".join(sorted(ws))
        best, best_score = None, 0.0
        with self._lock:
            for qws, qkey, it in self._index:
                if qkey == key:
                    return {**it, "a": brand.renew(it["a"])}
                same = len(ws & qws)
                if same < 2 and not (len(ws) == 1 and ws == qws):
                    continue
                # both ways: the child's question must be mostly covered, and so must the saved one
                score = min(same / len(ws), same / len(qws))
                if score >= MIN_OVERLAP and score > best_score:
                    best, best_score = it, score
        return {**best, "a": brand.renew(best["a"])} if best else None


def question_event(question: str, lang: str, source: str, answer: str = "", cls: int = 0,
                   name: str = "", screen: str = "") -> dict | None:
    """The sync payload for a question the answer bank could not answer (None: nothing worth sending)."""
    from .chat import QUESTION, norm
    q = scrub(question, name)
    key = question_key(q)
    n_words = len(clean(q).split())
    # "haan", "ok", half-heard noise while Didi waited: not a question for the team
    if len(key) < 3 or n_words < 2 or not (n_words >= 3 or QUESTION.search(norm(q)) or "?" in q):
        return None
    return {"q": q, "key": key, "lang": lang if lang in ("hi", "en") else "hi", "source": source[:12],
            "answer": scrub(answer, name, 600) if isinstance(answer, str) else "",
            "cls": max(0, min(12, int(cls or 0))), "screen": screen[:20]}
