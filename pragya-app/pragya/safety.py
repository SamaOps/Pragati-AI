"""Input/output safety for a children's app. Runs before and after any AI call."""
from __future__ import annotations

import json
import re
from pathlib import Path

URL_OR_PHONE = re.compile(r"(https?://|www\.|\b\d{10}\b|\+91)", re.I)
ALLOWED_SCRIPT = re.compile(r"^[\s\wऀ-ॿ.,!?;:'\"()\-–—।%+*/=@&#₹]*$")


class Safety:
    def __init__(self, content_dir: Path):
        cfg = json.loads((Path(content_dir) / "safety.json").read_text(encoding="utf-8"))
        self.messages = cfg["messages"]
        self._block = self._compile(cfg["block"])
        self._selfharm = self._compile(cfg["selfharm"])
        self._personal = self._compile(cfg["personal"])
        self._beliefs = self._compile(cfg.get("beliefs") or ["\u0000"])

    @staticmethod
    def _compile(words: list[str]):
        # Whole-word match; works for Devanagari too because we use explicit boundaries.
        parts = [re.escape(w.lower()) for w in words if w.strip()]
        return re.compile(r"(?<![\wऀ-ॿ])(" + "|".join(parts) + r")(?![\wऀ-ॿ])", re.I)

    def check_input(self, text: str) -> str | None:
        """Returns a message key if the text must not reach the AI, else None."""
        t = (text or "").lower()
        if self._selfharm.search(t):
            return "selfharm"
        if self._block.search(t):
            return "blocked"
        if self._personal.search(t):
            return "personal"
        return None

    def about_beliefs(self, text: str) -> bool:
        """Gods, religion, caste, political leaders: a fine question, but one the offline AI answers wrongly."""
        return bool(self._beliefs.search((text or "").lower()))

    def check_output(self, text: str, max_sentences: int = 3) -> bool:
        t = (text or "").strip()
        if not t or len(t) > 400:
            return False
        if self._block.search(t.lower()) or URL_OR_PHONE.search(t):
            return False
        if not ALLOWED_SCRIPT.match(t):
            return False  # other scripts / emojis / code
        sentences = [s for s in re.split(r"[.!?।]+", t) if s.strip()]
        return len(sentences) <= max_sentences
