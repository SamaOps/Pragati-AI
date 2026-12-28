"""Input/output safety for a children's app. Runs before and after any AI call."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

URL_OR_PHONE = re.compile(r"(https?://|www\.|\b\d{10}\b|\+91)", re.I)
ALLOWED_SCRIPT = re.compile(r"^[\s\wऀ-ॿ.,!?;:'\"()\-–—।%+*/=@&#₹]*$")


def plain(text: str) -> str:
    """Words only, in one spelling: "ड़" typed as one letter or two, "हूँ"/"हूं", "maar"/"mar", "don't"/"dont"."""
    t = unicodedata.normalize("NFD", (text or "").lower()).replace("\u093c", "").replace("\u0901", "\u0902")
    t = re.sub(r"['’]", "", t)
    t = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in t)
    return " ".join(t.replace("aa", "a").split())


class Safety:
    def __init__(self, content_dir: Path):
        cfg = json.loads((Path(content_dir) / "safety.json").read_text(encoding="utf-8"))
        self.messages = cfg["messages"]
        self._block = self._compile(cfg["block"])
        self._selfharm = self._compile(cfg["selfharm"])
        self._personal = self._compile(cfg["personal"])
        words = cfg.get("rule_words", {})
        self._distress = [(flag, self._rule(r, words)) for flag in ("selfharm", "abuse") for r in cfg.get(flag + "_rules", [])]
        self._beliefs = self._compile(cfg.get("beliefs") or ["\u0000"])

    @staticmethod
    def _compile(words: list[str]):
        # Whole-word match; works for Devanagari too because we use explicit boundaries.
        parts = [re.escape(w.lower()) for w in words if w.strip()]
        return re.compile(r"(?<![\wऀ-ॿ])(" + "|".join(parts) + r")(?![\wऀ-ॿ])", re.I)

    @staticmethod
    def _rule(rule: dict, words: dict):
        """(pattern, cancelling pattern or None) for one rule of safety.json; see its rules_comment."""
        def any_of(ws):
            return "(?:" + "|".join(r"\S*".join(re.escape(plain(p)) for p in w.split("*")) for w in ws) + ")"
        say = (r"(?: \S+){0,%d} " % rule.get("gap", 0)).join(any_of(words[g] if isinstance(g, str) else g) for g in rule["say"])
        whole = r"(?:^| )%s(?= |$)"
        return re.compile(whole % say), re.compile(whole % any_of(rule["not"])) if rule.get("not") else None

    def _in_distress(self, text: str) -> str | None:
        t = plain(text)
        return next((flag for flag, (say, no) in self._distress if say.search(t) and not (no and no.search(t))), None)

    def check_input(self, text: str) -> str | None:
        """Returns a message key if the text must not reach the AI, else None."""
        t = (text or "").lower()
        if self._selfharm.search(t):
            return "selfharm"
        distress = self._in_distress(t)  # before the blocked words: "मुझे मारते हैं" needs care, not "back to the lesson"
        if distress:
            return distress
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
