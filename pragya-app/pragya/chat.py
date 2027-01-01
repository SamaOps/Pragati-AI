"""Pragati didi's everyday conversation (ui/content/chat.json), from the AI Didi script.

Feelings ("डर लग रहा है", "bore ho raha"), questions about didi ("tum kaun ho"), the child's dreams and
interests ("mujhe doctor banna hai"), gentle limits ("mera homework kar do") and goodbyes with a goal
for tomorrow. Runs after commands and before the answer bank, so no existing command or answer changes.

Same rules as ui/js/chat.js (tests check that both agree):
  1. clean the text like the answer bank does (qa.clean), and treat ँ as ं;
  2. a phrase counts only as whole words; the longest matching phrase wins (ties: first in the file);
  3. "dream"/"interest" also match directly: a trigger ("banna hai") plus an answer ("doctor");
  4. after didi asks something ("तुम कैसे हो?"), the next reply within 90 s is matched to that question;
  5. long questions (over 14 words) are left to the answer bank and the AI;
  6. "my name is Ganesh" / "मेरा नाम गणेश है" / "main Ganesh hoon": didi says hello by name, remembers it for
     that child (desktop helper and lessons alike) and asks the next question (class, then hobbies).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import brand
from .qa import clean

FOLLOW_SECONDS = 90.0
STUCK_WINDOW_S = 600.0
STUCK_LIMIT = 3
MAX_WORDS = 14
NUMBER = re.compile("[0-9०-९]{3,}")
# A real question ("डायनासोर के कितने दाँत थे?") is never taken as just "an answer to didi's question".
QUESTION = re.compile(r"(?:^|\s)(?:kya|kyaa|kitne|kitna|kitni|kaise|kaisa|kyun|kyon|kyu|kaun|kab|kahan|kaha|konsa|kaunsa|"
                      r"क्या|कितने|कितना|कितनी|कैसे|कैसा|क्यों|क्यूं|कौन|कब|कहां|कौनसा|"
                      r"what|how|why|who|when|where|which)(?:\s|$)")
NAME_WORD = re.compile(r"[a-z\u0900-\u097f]{2,20}")
INTRO_MAX_WORDS = 12


def norm(text: str) -> str:
    return clean(str(text or "").replace("ँ", "ं"))


def _len(phrase: str) -> int:
    return len(phrase.split())


HER_NAME = re.compile(r"(?<!\S)(?:" + "|".join(re.escape(norm(n).strip()) for n in brand.CALLS) + r")(?!\S)")


class Chat:
    def __init__(self, content_dir: Path | None = None, data: dict | None = None, clock=time.monotonic):
        if data is None:
            p = Path(content_dir or ".") / "chat.json"
            data = brand.load(p) if p.is_file() else {}
        self.data = data
        self.clock = clock
        self.moments = [dict(m, _when=[norm(w).strip() for w in m.get("when", []) if norm(w).strip()])
                        for m in data.get("moments", [])]
        self.follow = {}
        for key, f in (data.get("follow") or {}).items():
            answers = [dict(a, _when=[norm(w).strip() for w in a.get("when", []) if norm(w).strip()])
                       for a in f.get("answers", [])]
            self.follow[key] = dict(f, answers=answers, _direct=[norm(w).strip() for w in f.get("direct", []) if norm(w).strip()])
        intro = data.get("intro") or {}
        by_len = lambda key: sorted(dict.fromkeys(norm(w).strip() for w in intro.get(key, []) if norm(w).strip()), key=lambda w: -len(w.split()))
        self._sure, self._maybe = by_len("sure"), by_len("maybe")
        self._skip = {norm(w).strip() for w in intro.get("skip", [])}
        self._end = {norm(w).strip() for w in intro.get("end", [])}
        self._not_names = {norm(w).strip() for w in intro.get("not_names", [])}
        # words didi already knows ("udaas", "tired", "doctor"): after "main ..." they are a feeling or a dream, not a name
        # (one-word phrases only: "गणेश चतुर्थी" must not stop a child called Ganesh)
        self._known = {p for m in self.moments for p in m["_when"] if " " not in p}
        self._known |= {p for f in self.follow.values() for a in f["answers"] for p in a["_when"] if " " not in p}
        self._names: dict[str, str] = {}
        self._turn: dict[str, int] = {}
        self._asked: dict[str, tuple[str, float]] = {}
        self._stuck: dict[str, list[float]] = {}
        self._goal = 0
        self._facts: dict[str, set[str]] = {}  # per child, what didi already knows today: name, class, interest, dream
        gk = data.get("get_to_know") or {}
        self._gk = gk
        self._refuse = sorted({norm(w).strip() for w in gk.get("refuse", []) if norm(w).strip()}, key=lambda w: -len(w.split()))

    # ------------------------------------------------------------ matching
    @staticmethod
    def _best(text: str, phrases: list[str]) -> int:
        """Length in words of the longest phrase found in `text` as whole words (0 = none)."""
        return max((_len(p) for p in phrases if f" {p} " in text), default=0)

    def find_name(self, text: str) -> str:
        """The name in "Hi, my name is Ganesh." -> "Ganesh"; "" when the child did not say a name."""
        t = norm(text)
        if not t.strip() or len(t.split()) > INTRO_MAX_WORDS:
            return ""
        for sure, phrases in ((True, self._sure), (False, self._maybe)):
            for p in phrases:
                at = t.find(f" {p} ")
                while at >= 0:
                    rest = t[at + len(p) + 2:].split()
                    while rest and rest[0] in self._skip:
                        rest = rest[1:]
                    if rest and NAME_WORD.fullmatch(rest[0]) and rest[0] not in self._not_names and rest[0] not in self._end and (
                            sure or (rest[0] not in self._known and (len(rest) == 1 or rest[1] in self._end))):
                        w = rest[0]
                        return w.title() if w.isascii() else w
                    at = t.find(f" {p} ", at + 1)
        return ""

    def _bare_name(self, text: str, scope: str) -> str:
        """Just "Ganesh" (or "Ganesh hai") right after didi asked "what is your name?"."""
        asked = self._asked.get(scope) or self._asked.get("guest:desktop")
        if not asked or asked[0] != "name":
            return ""
        # If the child hasn't given a name yet, keep accepting a 1-word name even after 5 minutes.
        if self.name_for(scope) and self.clock() - asked[1] > self._wait("name"):
            return ""
        t = HER_NAME.sub(" ", norm(text))  # "Sama Didi!" calls her; it is not a child called Sama
        words = [w for w in t.split() if w not in self._skip and w not in self._end
                 and w not in {"mera", "naam", "nam", "name", "my", "is", "मेरा", "नाम", "didi", "दीदी", "ji", "जी"}]
        if len(words) == 1 and NAME_WORD.fullmatch(words[0]) and words[0] not in self._not_names and words[0] not in self._known:
            return words[0].title() if words[0].isascii() else words[0]
        return ""

    def _refused(self, text: str, scope: str) -> bool:
        return self._asked.get(scope, ("",))[0] == "name" and bool(self._best(norm(text), self._refuse))

    def _wait(self, key: str) -> float:
        """How long an answer still counts: longer for the get-to-know questions (a shy child takes time)."""
        if self._gk and key in self._gk.get("order", []):
            return 60.0 * float(self._gk.get("follow_minutes", 5))
        return FOLLOW_SECONDS

    def _base(self, scope: str) -> str:
        return scope.split(":")[0]

    def _next_question(self, scope: str) -> tuple[str, dict]:
        """The next thing didi wants to know (and asks it), or ('done', the offer to start)."""
        gk, facts = self._gk, self._facts.setdefault(self._base(scope), set())
        nxt = next((k for k in gk.get("order", []) if k not in facts and k in gk.get("ask", {})), None)
        if not nxt:
            return "done", self._pick("gk:done", gk["done"])
        self._asked[scope] = (nxt, self.clock())
        return nxt, self._pick(f"gk:{nxt}", gk["ask"][nxt])

    def greet(self, scope: str = "default", name: str = "", intro: bool = False) -> dict:
        """Hello, then the next thing didi wants to know about the child (name, class, hobby, dream), one at a time."""
        name = self.name_for(scope) or name
        if name:
            self._facts.setdefault(self._base(scope), set()).add("name")
        if intro:  # the window just opened: always "I am Sama Didi", then the first question
            hello = self._pick("gk:hello_named", self._gk["hello_named"]) if name else self._pick("gk:hello", self._gk["hello"])
            self._turn["gk:hello"] = self._turn.get("gk:hello", 0) + (1 if name else 0)
        else:
            again = name or self._turn.get("gk:hello", 0)  # the full "I am Sama Didi" only the first time
            hello = self._pick("gk:hello_again", self._gk["hello_again"]) if again else self._pick("gk:hello", self._gk["hello"])
        key, ask = self._next_question(scope)
        line = {k: f"{hello[k]} {ask[k]}" for k in ask}
        return {"text": self._fill(line, name), "source": "chat", "id": f"get_to_know:{key}", "mood": "happy", "alts": []}

    def answers_question(self, text: str, scope: str = "default") -> bool:
        """True when `text` is a clear answer to the question didi just asked ("6 class mein" after "which class?").
        The desktop helper then lets didi reply before it looks for app names like "class" -> Lessons."""
        if self._bare_name(text, scope) or self._refused(text, scope):
            return True
        hit = self.match(text, scope)
        return bool(hit and hit[0] == "follow" and hit[1][1] is not None and self._asked.get(scope, ("",))[0] == hit[1][0])

    def name_for(self, scope: str = "default") -> str:
        """The name a child told didi today ("" if none). Shared by the desktop helper and lessons."""
        return self._names.get(scope.split(":")[0], "")

    def match(self, text: str, scope: str = "default") -> tuple[str, dict] | None:
        """('moment', m) | ('follow', (key, answer_or_None)) | None."""
        t = norm(text)
        words = t.split()
        if not words or len(words) > MAX_WORDS:
            return None
        cands: list[tuple[int, int, str, object]] = []
        asked = self._asked.get(scope)
        if asked and self.clock() - asked[1] <= self._wait(asked[0]) and asked[0] in self.follow:
            f = self.follow[asked[0]]
            best_a, best_n = None, 0
            for a in f["answers"]:
                n = self._best(t, a["_when"])
                if n > best_n:
                    best_a, best_n = a, n
            if best_a is not None:
                cands.append((best_n + 1, 0, "follow", (asked[0], best_a)))  # the question just asked comes first
            elif f.get("else") and len(words) <= 8 and not (QUESTION.search(t) or "?" in text):
                cands.append((0.5, 0, "follow", (asked[0], None)))  # any clear topic ("bye didi") wins over "else"
        for order, (key, f) in enumerate(self.follow.items()):
            trig = self._best(t, f["_direct"])
            if not trig:
                continue
            best_a, best_n = None, 0
            for a in f["answers"]:
                if a.get("only_follow"):
                    continue
                n = self._best(t, a["_when"])
                if n > best_n:
                    best_a, best_n = a, n
            if best_a is not None:
                cands.append((trig + best_n, 1 + order, "follow", (key, best_a)))
        has_number = bool(NUMBER.search(t))
        for order, m in enumerate(self.moments):
            if m.get("with_number") and not has_number:
                continue
            if m.get("max_words") and len(words) > m["max_words"]:
                continue
            n = self._best(t, m["_when"])
            if n:
                cands.append((n, 100 + order, "moment", m))
        if not cands:
            return None
        cands.sort(key=lambda c: (-c[0], c[1]))
        return cands[0][2], cands[0][3]

    # ------------------------------------------------------------ replies
    def _pick(self, key: str, say: dict) -> dict:
        n = self._turn.get(key, 0)
        self._turn[key] = n + 1
        hi, en = say.get("hi") or [""], say.get("en") or [""]
        return {"hi": hi[n % len(hi)], "en": en[n % len(en)]}

    def _fill(self, text: dict, name: str) -> dict:
        goals = self.data.get("goals") or [{"hi": "", "en": ""}]
        goal = goals[self._goal % len(goals)]
        out = {}
        for lang, s in text.items():
            if "{goal}" in s:
                s = s.replace("{goal}", goal.get(lang, ""))
            if name:
                s = s.replace("{name}", name)
            else:  # "नमस्ते, {name}!" -> "नमस्ते!"
                s = re.sub(r"\s*,\s*\{name\}", "", s).replace("{name}", "")
            out[lang] = re.sub(r"\s{2,}", " ", s).strip()
        if any("{goal}" in s for s in text.values()):
            self._goal += 1
        return out

    def reply(self, text: str, name: str = "", scope: str = "default") -> dict | None:
        """{'text': {'hi','en'}, 'source': 'chat', 'id', 'mood'} or None when this is not small talk."""
        told = self.find_name(text) or self._bare_name(text, scope)
        facts = self._facts.setdefault(self._base(scope), set())
        if not told and self._refused(text, scope) and self._gk:
            facts.add("name")  # do not ask again today
            line = self._pick("gk:no_name", self._gk["no_name"])
            _, ask = self._next_question(scope)
            return {"text": {k: f"{line[k]} {ask[k]}" for k in line}, "source": "chat", "id": "get_to_know:no_name", "mood": "nod", "alts": []}
        if told and any(m["id"] == "my_name" for m in self.moments):
            facts.add("name")
            self._names[scope.split(":")[0]] = told
            hit = ("moment", next(m for m in self.moments if m["id"] == "my_name"))
        else:
            hit = self.match(text, scope)
        if not hit:
            return None
        name = told or self.name_for(scope) or name
        if name:
            facts.add("name")
        kind, obj = hit
        self._asked.pop(scope, None)
        mentor = False
        if kind == "moment":
            m = obj
            say = m.get("say_noname") if (not name and m.get("say_noname")) else m["say"]
            n = self._turn.get(m["id"], 0)
            line = self._pick(m["id"], say)
            ask = m.get("ask")
            if m.get("ask_each"):
                ask = m["ask_each"][n % len(m["ask_each"])]
            if ask:
                self._asked[scope] = (ask, self.clock())
            mentor = bool(m.get("mentor"))
            mid, mood = m["id"], m.get("mood", "")
            if m.get("tag") == "stuck":
                now = self.clock()
                hist = [x for x in self._stuck.get(scope, []) if now - x <= STUCK_WINDOW_S] + [now]
                self._stuck[scope] = hist
                if len(hist) >= STUCK_LIMIT and self.data.get("stuck_mentor"):
                    self._stuck[scope] = []
                    extra = self.data["stuck_mentor"]
                    line = {k: f"{v} {extra.get(k, '')}".strip() for k, v in line.items()}
        else:
            key, a = obj
            f = self.follow[key]
            facts.add(key)
            if a is None:
                line = self._pick(f"{key}:else", f["else"])
                mid, mood = f"{key}:else", "happy"
            else:
                idx = f["answers"].index(a)
                line = self._pick(f"{key}:{idx}", a["say"])
                mid, mood = f"{key}:{idx}", a.get("mood", "clap" if key == "dream" else "happy")
                mentor = bool(a.get("mentor"))
            if f.get("then"):  # keep talking: after the class, ask about hobbies
                self._asked[scope] = (f["then"], self.clock())
            elif self._gk and key in self._gk.get("order", []):  # the last get-to-know answer: now, what shall we do?
                k2, more = self._next_question(scope)
                line = {k: f"{line[k]} {more[k]}" for k in line}
        if mentor and self.data.get("mentor"):
            line = {k: f"{v} {self.data['mentor'].get(k, '')}".strip() for k, v in line.items()}
        return {"text": self._fill(line, (name or "").strip()), "source": "chat", "id": mid, "mood": mood,
                "alts": []}
