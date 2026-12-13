"""Children's names typed in English letters ("Aman", "Priya"), written in Devanagari for the Hindi voice.

A Hindi voice reads Devanagari only: "शाबाश, Aman!" came out garbled. Indian names are written in English the
way they sound, so simple sound rules get them close: Aman -> अमन, Priya -> प्रिया, Pooja -> पूजा,
Anjali -> अंजली, Rohit -> रोहित. Used only for capitalised words the pronunciation list (pronounce.json)
does not know. Same rules as nameToDevanagari() in ui/js/voice.js (tests check that both agree).
"""
from __future__ import annotations

import re

# Longest first. Consonants: (letters, Devanagari consonant).
CONS = [
    ("chh", "छ"), ("ksh", "क्ष"), ("shr", "श्र"), ("gya", "ज्ञ"),
    ("kh", "ख"), ("gh", "घ"), ("ch", "च"), ("jh", "झ"), ("th", "थ"), ("dh", "ध"), ("ph", "फ"), ("bh", "भ"),
    ("sh", "श"), ("ng", "ङ्ग"),
    ("k", "क"), ("g", "ग"), ("c", "क"), ("j", "ज"), ("t", "त"), ("d", "द"), ("n", "न"), ("p", "प"),
    ("f", "फ़"), ("b", "ब"), ("m", "म"), ("y", "य"), ("r", "र"), ("l", "ल"), ("v", "व"), ("w", "व"),
    ("s", "स"), ("h", "ह"), ("z", "ज़"), ("q", "क"), ("x", "क्स"),
]
# Vowels: (letters, on its own, as a sign after a consonant). "a" after a consonant is the built-in sound.
VOWELS = [
    ("aa", "आ", "ा"), ("ee", "ई", "ी"), ("ii", "ई", "ी"), ("oo", "ऊ", "ू"), ("uu", "ऊ", "ू"),
    ("ai", "ऐ", "ै"), ("au", "औ", "ौ"), ("ou", "औ", "ौ"),
    ("a", "अ", ""), ("i", "इ", "ि"), ("u", "उ", "ु"), ("e", "ए", "े"), ("o", "ओ", "ो"),
]
HALANT = "्"
WORD = re.compile(r"(?<![A-Za-z])[A-Z][a-z]{1,15}(?![A-Za-z])")


def _take(word: str, i: int, table):
    for row in table:
        if word.startswith(row[0], i):
            return row
    return None


def name_to_devanagari(word: str) -> str:
    w = re.sub(r"([bcdfghjklmnpqrstvwxyz])\1", r"\1", word.lower())  # Sunny, Mohammed: one sound
    out, i, prev_cons = [], 0, False
    word = w
    while i < len(w):
        v = _take(w, i, VOWELS)
        if v:
            letters, alone, sign = v
            end = i + len(letters) == len(w)
            if letters == "a" and end and prev_cons:
                sign = "ा"  # Riya, Pooja, Neha: a final "a" is long
            if letters == "i" and end:
                alone, sign = "ई", "ी"  # Anjali, Shanti
            out.append(sign if prev_cons else alone)
            prev_cons = False
            i += len(letters)
            continue
        c = _take(w, i, CONS)
        if not c:  # not a letter we know: keep it
            out.append(word[i])
            prev_cons = False
            i += 1
            continue
        letters, deva = c
        nxt = i + len(letters)
        if letters == "y" and nxt == len(w) and prev_cons:  # Sunny, Ricky
            out.append("ी")
            prev_cons = False
            i = nxt
            continue
        if (letters in ("n", "m") and prev_cons is False and out and nxt < len(w) and w[nxt] not in "yrlvwh"
                and _take(w, nxt, CONS) and not _take(w, nxt, VOWELS)):
            out.append("ं")  # Anjali, Champa: n or m before a consonant is a nasal dot
            i = nxt
            continue
        if prev_cons:
            out.append(HALANT)  # two consonants together: Priya -> प्र
        out.append(deva)
        prev_cons = True
        i = nxt
    return "".join(out)


def names_in_hindi(text: str) -> str:
    """Every capitalised English word in a Hindi line, written in Devanagari."""
    return WORD.sub(lambda m: name_to_devanagari(m.group(0)), text)
