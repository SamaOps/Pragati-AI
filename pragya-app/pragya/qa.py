"""Pragati's question matcher. Same rules as ui/js/qa.js (tests check that both agree):
  1. clean the question: lower case, keep letters, marks, digits and @;
  2. find ideas: every word or phrase in faq.json "syn" (longest first, each word used once);
  3. score every answer: rarer ideas count more; answers whose "need" ideas are missing are skipped;
  4. best answer wins; close runners-up are offered as "did you mean";
  5. but if the best answer rests only on broad ("weak") ideas like screen or laptop, and the question has a
     word we don't know (not an idea, not a "stop" word), Pragati doesn't guess: no answer, the guess becomes
     "did you mean". ("स्क्रीन पर ब्लूटूथ का निशान" must not get the general screen answer.)
"""
from __future__ import annotations

import math
import unicodedata


def clean(s: str) -> str:
    """Lower-case words with single spaces around them. The nukta dot is dropped (ज़ = ज, फ़ = फ)
    because speech recognition writes these words both ways."""
    out = []
    for ch in unicodedata.normalize("NFD", str(s).lower()).replace("\u093c", ""):
        out.append(ch if ch == "@" or unicodedata.category(ch)[0] in "LMN" else " ")
    return " " + " ".join("".join(out).split()) + " "



# Sound-alike spelling, for the school knowledge bank: speech recognition writes "बाहरत की राज्दानी" for
# "भारत की राजधानी". Folding both the question and the bank's words the same way makes them meet:
# aspirated letters become plain (ध -> द, भ -> ब), long vowels short (ी -> ि), श/ष -> स, ण -> न, and ह and
# the halant are dropped (but ह after a half letter stays: चिन्ह is not चीन). Roman Hindi gets the same treatment (bh -> b, aa -> a). Same as fold() in ui/js/qa.js.
_FOLD = str.maketrans({
    "ख": "क", "घ": "ग", "छ": "च", "झ": "ज", "ठ": "ट", "ढ": "ड", "थ": "त", "ध": "द", "फ": "प", "भ": "ब",
    "ण": "न", "ष": "स", "श": "स", "ी": "ि", "ू": "ु", "ई": "इ", "ऊ": "उ", "ँ": "ं", "ृ": "ि", "ऋ": "रि",
    "ै": "े", "ौ": "ो", "ऐ": "ए", "औ": "ओ", "ह": None, "्": None,
})
_ROMAN_FOLD = [("chh", "ch"), ("aa", "a"), ("ee", "i"), ("oo", "u"), ("bh", "b"), ("dh", "d"), ("th", "t"),
               ("kh", "k"), ("gh", "g"), ("ph", "p"), ("sh", "s"), ("w", "v"), ("z", "j")]


def fold(text: str) -> str:
    s = clean(text).replace("्ह", "\x01").translate(_FOLD).replace("\x01", "ह")  # चिन्ह keeps its ह (≠ चीन)
    for a, b in _ROMAN_FOLD:
        s = s.replace(a, b)
    return " " + " ".join(s.split()) + " "


def fold_kb(kb: dict) -> dict:
    """The same bank with every idea word and stop word folded: Matcher(fold_kb(kb)).match(fold(question))."""
    return dict(kb, syn={k: [fold(w).strip() for w in v] for k, v in kb.get("syn", {}).items()},
                stop=[fold(w).strip() for w in kb.get("stop", [])])


class Matcher:
    def __init__(self, kb: dict):
        self.items = kb.get("items", [])
        phrases = []
        for idea, words in kb.get("syn", {}).items():
            for w in words:
                c = clean(w).strip()
                if c:
                    phrases.append((c, idea))
        # longest first; ties in plain code-point order (same as the JS sort)
        self.phrases = sorted(phrases, key=lambda p: (-len(p[0]), p[0]))
        self.df: dict[str, int] = {}
        for it in self.items:
            for c in set(it["k"] + it.get("need", [])):
                self.df[c] = self.df.get(c, 0) + 1
        self.n = len(self.items)
        self.weak = set(kb.get("weak", []))
        self.stop = {clean(w).strip() for w in kb.get("stop", [])}

    def _scan(self, text: str) -> tuple[set[str], list[str]]:
        """The ideas in the question, and the words left over."""
        s, found = clean(text), set()
        for p, idea in self.phrases:
            pad = " " + p + " "
            if pad in s:
                found.add(idea)
                s = s.replace(pad, "  ")
        return found, s.split()

    def ideas(self, text: str) -> set[str]:
        return self._scan(text)[0]

    def unknown_words(self, text: str) -> list[str]:
        """Real words we know nothing about (not grammar, not numbers, at least 3 letters)."""
        return [w for w in self._scan(text)[1] if w not in self.stop and not w.isdigit() and len(w) >= 3]

    def related(self, text: str, n: int = 3) -> list[dict]:
        """Answers that share any idea with the question (for grounding the AI model's reply)."""
        found = self.ideas(text)
        hits = [(sum(1 for c in it["k"] if c in found), i, it) for i, it in enumerate(self.items)]
        return [it for h, i, it in sorted(hits, key=lambda x: (-x[0], x[1])) if h][:n]

    def match(self, text: str) -> dict:
        found, rest = self._scan(text)
        scored = []
        for order, it in enumerate(self.items):
            need = it.get("need", [])
            allc = list(dict.fromkeys(it["k"] + need))
            if any(c not in found for c in need):
                continue
            hit = [c for c in allc if c in found]
            if not hit:
                continue
            w = sum(math.log(1 + self.n / self.df[c]) for c in hit)
            scored.append((w * (0.6 + 0.4 * len(hit) / len(allc)), len(allc), order, it, hit))
        scored.sort(key=lambda x: (-x[0], x[1], x[2]))
        if not scored or scored[0][0] < 1.0:
            return {"found": sorted(found), "item": None, "alts": []}
        best = scored[0][0]
        alts = [x[3] for x in scored[1:] if x[0] >= 0.8 * best][:2]
        unknown = [w for w in rest if w not in self.stop and not w.isdigit() and len(w) >= 3]
        if unknown and all(c in self.weak for c in scored[0][4]):
            return {"found": sorted(found), "item": None, "alts": [scored[0][3]] + alts[:1], "unknown": unknown}
        return {"found": sorted(found), "item": scored[0][3], "score": round(best, 2), "alts": alts}
