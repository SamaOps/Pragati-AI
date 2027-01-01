"""Stage 3 of the AI Didi concept note: writing a good prompt is a skill, not a shortcut.

The formula: WHO I am + WHAT I want + in what FORMAT. Didi checks a child's prompt against it and
asks one coaching question about the missing part; she never writes the prompt for them.
Works offline and without the AI model (plain word rules, Hindi, Hinglish and English)."""
from __future__ import annotations

import re

from . import brand

WHO = (r"\bi am\b", r"\bi'm\b", r"\bmy name\b", r"\bmain\b", r"\bmai\b", r"\bmera naam\b", r"\bmeri\b", r"\bstudent\b",
       r"\bclass \d", r"\bkaksha\b", "मैं", "मेरा नाम", "मेरी", "छात्र", "कक्षा", r"\bas a\b", r"\bi run\b", r"\bi have\b")
WANT = (r"\bwrite\b", r"\bmake\b", r"\bcreate\b", r"\bexplain\b", r"\btranslate\b", r"\bhelp\b", r"\bgive\b", r"\btell\b",
        r"\bsuggest\b", r"\bplan\b", r"\blist\b", r"\bdesign\b", r"\blikh", r"\bbana", r"\bsamjha", r"\bbata", r"\banuvad\b",
        r"\bchahiye\b", r"\bchahta\b", r"\bchahti\b", r"\bwant\b", r"\bneed\b", "लिख", "बना", "समझा", "बता", "अनुवाद", "चाहिए",
        "चाहता", "चाहती", "सुझा")
FORMAT = (r"\bpoints?\b", r"\blist\b", r"\btable\b", r"\bletter\b", r"\bemail\b", r"\bposter\b", r"\bparagraph\b", r"\bsteps?\b",
          r"\bbullets?\b", r"\blines?\b", r"\bwords?\b", r"\bshort\b", r"\bsimple\b", r"\bin hindi\b", r"\bin english\b",
          r"\bhindi me", r"\benglish me", r"\b\d+\s*(lines?|points?|words?|sentences?|line|shabd|baatein)\b", r"\bresume\b",
          r"\bheading\b", "पॉइंट", "सूची", "लाइन", "शब्दों", "टेबल", "चिट्ठी", "छोटा", "आसान", "हिंदी में", "अंग्रेज़ी में", "कदम")

PARTS = ("who", "what", "format")
COACH = {
    "who": {"en": "Good start! Now tell the AI who you are. For example: I am a class 7 student.",
            "hi": "अच्छी शुरुआत! अब AI को बताओ कि तुम कौन हो। जैसे: मैं कक्षा 7 का छात्र हूँ।"},
    "what": {"en": "What exactly do you want? Use a doing word: write, make, explain or translate.",
             "hi": "तुम्हें ठीक-ठीक क्या चाहिए? एक काम वाला शब्द लिखो: लिखो, बनाओ, समझाओ या अनुवाद करो।"},
    "format": {"en": "In what shape do you want the answer? For example: in 5 points, a short letter, or simple Hindi.",
               "hi": "जवाब किस रूप में चाहिए? जैसे: 5 पॉइंट में, एक छोटी चिट्ठी, या आसान हिंदी में।"},
    "short": {"en": "Write a little more. A good prompt is at least one full sentence.",
              "hi": "थोड़ा और लिखो। अच्छा प्रॉम्प्ट कम से कम एक पूरा वाक्य होता है।"},
    "done": {"en": "Excellent prompt! It says who you are, what you want, and the format.",
             "hi": "बहुत बढ़िया प्रॉम्प्ट! इसमें है कि तुम कौन हो, क्या चाहिए, और किस रूप में।"},
}


def _has(text: str, pats) -> bool:
    return any(re.search(p, text) for p in pats)


def check_prompt(prompt: str) -> dict:
    """{'parts': {'who','what','format': bool}, 'score': 0-3, 'next': coaching key, 'coach': {'en','hi'}}"""
    t = " ".join(str(prompt or "").lower().split())
    parts = {"who": _has(t, WHO), "what": _has(t, WANT), "format": _has(t, FORMAT)}
    score = sum(parts.values())
    nxt = "short" if len(t.split()) < 4 else next((p for p in PARTS if not parts[p]), "done")
    return {"parts": parts, "score": score, "next": nxt, "coach": COACH[nxt], "words": len(t.split())}


TRY_SYSTEM = (
    "/no_think\nYou are " + brand.EN + " helping a school student (age 10-17) in India practise using AI. "
    "Answer the student's request helpfully and safely, in {language}, in the format they asked for. "
    "Keep it under 90 words. Use simple words. Never ask for or include phone numbers, addresses or passwords. "
    "If the request is not suitable for a child, reply only: {refusal}"
)
