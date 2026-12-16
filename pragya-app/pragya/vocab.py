"""Fix tech words that Whisper spells wrongly in Hindi script.

Children ask about English tech words inside Hindi sentences ("wifi kya hai"). Whisper usually hears
the sound right but spells it a little differently each time: वाईपाई for वाईफाई, पास्वर्त for पासवर्ड,
ब्राउडर for ब्राउज़र. Then the answer bank does not recognise the word and the question goes to the
AI, or nowhere. Instead of adding every wrong spelling by hand, each Hindi word is turned into a rough
sound key (similar sounds share a letter) and compared with the keys of our tech words. Only longer
words may differ by a sound, so everyday Hindi words are never changed (tests/test_vocab.py checks
every Hindi word in our content).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

# Tech words children ask about that are not in tech_terms.json: said this way, written this way.
EXTRA_WORDS = [
    "बटन", "माउस", "कीबोर्ड", "स्क्रीन", "लैपटॉप", "कंप्यूटर", "नोटपैड", "कैलकुलेटर", "टाइपिंग",
    "चार्जर", "बैटरी", "वॉल्यूम", "स्पीकर", "कैमरा", "वेबसाइट", "गूगल", "यूट्यूब", "डाउनलोड",
    "प्रिंटर", "मॉनिटर", "टचपैड", "ब्लूटूथ", "सेटिंग्स", "डिलीट", "कॉपी", "पेस्ट",
]

# Everyday words that sound close to a tech word but are not one: never changed ("तुम बेस्ट हो" is not पेस्ट).
KEEP_WORDS = ["बेस्ट", "यूट्यूबर", "टेस्ट", "पोस्ट", "बस्ता", "पास्ता", "पॉइंट", "पॉइंट्स",
              # words of the class syllabus
              "प्रोसेस", "प्रोग्रामों", "सॉर्टेड", "शेडिंग", "टाइमिंग", "कॉफ़ी", "काफ़ी", "बजाना"]

# Sound classes: letters that Whisper swaps for each other share one key letter.
_CLASSES = {
    "k": "कखगघक़ख़ग़", "c": "चछजझज़", "T": "टठडढड़ढ़", "t": "तथदध", "p": "पफबभफ़", "v": "व",
    "m": "म", "n": "नणङञं", "y": "य", "r": "रऋ", "l": "लळ", "s": "शषस", "h": "ह",
    "a": "अआाऑॉ", "i": "इईिी", "u": "उऊुू", "e": "एऐेै", "o": "ओऔोौ",
}
_KEY = {ch: k for k, chars in _CLASSES.items() for ch in chars if ch != "़"}  # the nukta dot is not a sound
# Hindi letters, not the । full stop; "वाई-पाइ" is one word
_DEVA_WORD = re.compile("[ऀ-ॣ०-ॿ]+(?:-[ऀ-ॣ०-ॿ]+)*")


def is_deva(word: str) -> bool:
    return any("ऀ" <= ch <= "ॿ" for ch in word)


def sound_key(word: str) -> str:
    """'पासवर्ड' -> 'pasvrT'. Vowel signs and the halant are kept only as far as they change the sound."""
    out = []
    for ch in word:
        k = _KEY.get(ch)
        if k and not (out and out[-1] == k and k in "aiueo"):  # "ाई" and "ई" say the same vowel once
            out.append(k)
    return "".join(out)


def _distance(a: str, b: str, limit: int) -> int:
    """Edit distance, stopping early once it is above `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return prev[-1]


def _allowed(n: int) -> int:
    """How many sounds may differ for a word whose key has `n` letters."""
    return 0 if n < 6 else (1 if n < 9 else 2)


class Vocab:
    def __init__(self, content_dir: Path | None = None, words: list[str] | None = None):
        pairs = [(w, w) for w in (words or [])]  # (how it may be heard, how we write it)
        if content_dir is not None:
            try:
                terms = json.loads((Path(content_dir) / "tech_terms.json").read_text(encoding="utf-8"))["terms"]
            except (OSError, ValueError, KeyError):
                terms = []
            for t in terms:
                deva = [k for k in t.get("keys", []) if is_deva(k) and " " not in k.strip()]
                # Other spellings of the first Hindi key (पाइडन for पाइथन) are written like it;
                # other words in the list (फ़ाइल next to फ़ोल्डर) stay themselves.
                main = sound_key(deva[0]) if deva else ""
                pairs += [(k, deva[0] if _distance(sound_key(k), main, 2) <= 2 else k) for k in deva]
            pairs += [(w, w) for w in EXTRA_WORDS]
        self.words: dict[str, str] = {}  # sound key -> how we write the word
        for heard, written in pairs:
            key = sound_key(heard)
            if len(key) >= 3:
                self.words.setdefault(key, written)
        self.keep = {sound_key(w) for w in KEEP_WORDS} - set(self.words)
        self._by_len: dict[int, list[str]] = {}
        for key in self.words:
            self._by_len.setdefault(len(key), []).append(key)

    def match(self, word: str) -> str | None:
        """Our spelling of `word` if it sounds like one of our tech words, else None."""
        if word in KEEP_WORDS:  # spelled exactly as an everyday word: keep it
            return None
        key = sound_key(word)
        if len(key) < 4:  # too short to tell apart from everyday words (बिन / पिन)
            return None
        if key in self.keep:
            return None
        if key in self.words:
            return self.words[key]
        limit = _allowed(len(key))
        best, best_d = None, limit + 1
        for n in range(len(key) - limit, len(key) + limit + 1):
            for cand in self._by_len.get(n, []):
                if _allowed(min(len(cand), len(key))) < 1 or cand[0] != key[0]:
                    continue
                d = _distance(key, cand, limit)
                if d < best_d:
                    best, best_d = cand, d
        return self.words[best] if best else None

    def fix(self, text: str) -> tuple[str, int]:
        """Text with misheard tech words spelled our way, and how many tech words it has."""
        found = 0

        def repl(m: re.Match) -> str:
            nonlocal found
            w = self.match(m.group(0))
            if w:
                found += 1
                return w
            return m.group(0)

        fixed = _DEVA_WORD.sub(repl, text or "")
        latin = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z-]+", fixed)}
        found += len(latin & LATIN_TECH)
        return fixed, found


# Tech words in English spelling (from English-mode transcripts), used only to judge which pass is better.
LATIN_TECH = {
    "wifi", "wi-fi", "browser", "internet", "python", "folder", "file", "desktop", "icon", "cursor", "mouse",
    "keyboard", "button", "click", "notepad", "paint", "calculator", "password", "app", "apps", "window",
    "windows", "laptop", "computer", "screen", "email", "usb", "pdf", "cpu", "ram", "ai", "coding", "save",
    "taskbar", "shortcut", "scroll", "download", "google", "youtube", "website", "battery", "volume",
}
