"""
Computer studies for Classes 5-12 (ui/content/syllabus.json), matched to the class the student told us.

- A class has parts (the units of the official syllabus, with their marks), a part has chapters ("units" in the
  file), and a chapter has topics ("cards"). A topic has its goal, an explanation, key points, an example, code,
  a common mistake, something to try, two questions, and the ways children ask for it ("ram aur rom mein antar").
  The same cards are the answers here and the lessons and notes in the app.
- match() looks in the student's own class first, then in the nearest classes. A topic from a higher class gets
  a short first answer and says which class studies it.
- search() is the retrieval for questions no card answers directly ("why does RAM lose its data"): the best topics
  and the best sentences in them. The AI answers from these notes (llm.py); without the AI the sentence is the answer.
- Everything works offline. A newer syllabus downloaded by sync.py is kept in the data folder and used instead of
  the one in the app; the newer version always wins, and a broken file is never used.

Same rules as ui/js/syllabus.js (tests check that both agree).
"""
from __future__ import annotations

import json
import math
import re
import threading
from pathlib import Path

from .qa import fold

CLASSES = range(5, 13)
TEXTS = ("title", "goal", "say", "simple", "example", "wrong", "right", "try")  # in English and Hindi, for every topic


def version_key(v) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "")))


def _two(x) -> bool:
    return isinstance(x, dict) and all(isinstance(x.get(k), str) and x[k].strip() for k in ("en", "hi"))


def problems(data) -> list[str]:
    """Why this syllabus cannot be used ([] when it is fine). Checked before a downloaded file replaces anything."""
    out: list[str] = []
    if not isinstance(data, dict) or not version_key(data.get("version")):
        return ["no version"]
    classes = data.get("classes")
    if not isinstance(classes, list) or not all(isinstance(c, dict) for c in classes):
        return ["no classes"]
    if sorted(c.get("cls") for c in classes if isinstance(c.get("cls"), int)) != list(CLASSES):
        out.append("classes 5 to 12 must each be there once")
    if not isinstance(data.get("stop", []), list):
        out.append("stop must be a list")
    if not isinstance(data.get("same", {}), dict) or not all(isinstance(v, str) for v in data.get("same", {}).values()):
        out.append("same must be a map of words")
    seen: set[str] = set()
    try:
        for c in classes:
            if not _two(c.get("title")) or not c.get("units"):
                out.append(f"class {c.get('cls')}: title or units missing")
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(c.get("color", ""))):
                out.append(f"class {c.get('cls')}: color")
            parts = [p.get("id") for p in c.get("parts") or []]
            if not parts or not all(_two(p.get("title")) for p in c["parts"]):
                out.append(f"class {c.get('cls')}: parts")
            for u in c.get("units") or []:
                uid = str(u.get("id", ""))
                if not re.fullmatch(rf"k{c.get('cls')}_[a-z0-9]+", uid) or uid in seen:
                    out.append(f"unit id {uid!r}")
                seen.add(uid)
                if not _two(u.get("title")) or not u.get("cards") or u.get("part") not in parts:
                    out.append(f"{uid}: title, cards or part missing")
                for k in u.get("cards") or []:
                    kid = str(k.get("id", ""))
                    if not kid.startswith(uid + "_") or kid in seen or not re.fullmatch(r"[a-z0-9_]+", kid):
                        out.append(f"card id {kid!r}")
                    seen.add(kid)
                    if kid == uid + "_test":
                        out.append(f"{kid}: that name is for the chapter test")
                    if not all(_two(k.get(f)) for f in TEXTS) or not k.get("points") or not all(_two(p) for p in k["points"]):
                        out.append(f"{kid}: text missing in English or Hindi")
                    for q in k.get("quiz") or [{}]:
                        opts = q.get("options") or []
                        if not (_two(q.get("say")) and len(opts) >= 2 and all(_two(o) for o in opts)
                                and isinstance(q.get("answer"), int) and 0 <= q["answer"] < len(opts)):
                            out.append(f"{kid}: quiz")
                    if not k.get("ask") or not all(isinstance(a, str) and a.strip() for a in k["ask"]):
                        out.append(f"{kid}: ask")
    except (AttributeError, TypeError) as e:
        out.append(f"broken: {e}")
    return out


def sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?।])\s+", text.strip())


_HOW_TO = re.compile(r"\bhow (?:do|can|to|should)\b|\bkaise\b|कैसे")
_PLURAL = re.compile(r"(?<=^[a-z]{3})(?<!s)s$|(?<=[a-z]{4})(?<!s)(?<!^http)s$")


def words_of(text: str, same: dict[str, str]) -> list[str]:
    """The words of a text, folded (qa.py), with one spelling for words written both ways (रैम and RAM) and for
    English plurals (bytes and byte)."""
    return [_PLURAL.sub("", same.get(w, w)) for w in fold(text).split()]


def asked_sentence(say: dict, asked: list[str], same: dict[str, str]) -> dict:
    """The one sentence (in both languages) that has the most of the asked words; the first one if none has."""
    en, hi = sentences(say["en"]), sentences(say["hi"])
    best, top = 0, 0
    if len(en) == len(hi):
        for i, pair in enumerate(zip(en, hi)):
            words = set(words_of(" ".join(pair), same))
            n = sum(w in words for w in asked)
            if n > top:
                best, top = i, n
    return {"en": en[best], "hi": hi[best]}


def _chunks(k: dict) -> list[dict]:
    """The pieces of a topic that can answer a question on their own, most useful first."""
    en, hi = sentences(k["say"]["en"]), sentences(k["say"]["hi"])
    say = [{"en": a, "hi": b} for a, b in zip(en, hi)] if len(en) == len(hi) else [k["say"]]
    return say + k["points"] + [k["right"], k["example"]]


def told(k: dict, asked: list[str], same: dict[str, str]) -> dict:
    """What a topic says about the asked words: its explanation, or, when that does not mention them, the key points
    that do ("fetchone aur fetchall mein antar" is in the points)."""
    has = lambda t: {w for w in asked if w in set(words_of(t["en"] + " " + t["hi"], same))}  # noqa: E731
    in_say = has(k["say"])
    left, picked = [w for w in asked if w not in in_say], []
    for p in sorted(k["points"], key=lambda p: -len(has(p))):  # sorted() keeps the order of equals
        got = has(p).intersection(left)
        if got and len(picked) < 3:
            picked.append(p)
            left = [w for w in left if w not in got]
    if not picked:
        return k["say"]
    picked.sort(key=k["points"].index)
    if in_say and not in_say <= set().union(*(has(p) for p in picked)):
        picked.insert(0, asked_sentence(k["say"], [w for w in asked if w in in_say], same))
    return {lang: " ".join(p[lang] for p in picked) for lang in ("en", "hi")}


class Syllabus:
    def __init__(self, bundled: Path, saved: Path | None = None, log=lambda *_: None):
        self.log = log
        self.saved = Path(saved) if saved else None
        self._lock = threading.Lock()
        self.data: dict = {"version": "", "classes": []}
        self._cards: list[dict] = []
        self._stop: set[str] = set()
        self._same: dict[str, str] = {}
        self._df: dict[str, int] = {}
        self._avg = 1.0
        for path in (Path(bundled), self.saved):
            data = self._read(path)
            if data and version_key(data["version"]) > version_key(self.version):
                self._use(data)

    def _read(self, path: Path | None) -> dict | None:
        if path is None or not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            self.log(f"syllabus: {path.name} not used ({type(e).__name__})")
            return None
        bad = problems(data)
        if bad:
            self.log(f"syllabus: {path.name} not used ({bad[0]})")
            return None
        return data

    def _use(self, data: dict) -> None:
        cards: list[dict] = []
        same = {fold(a).strip(): fold(b).strip() for a, b in (data.get("same") or {}).items()}
        for c in data["classes"]:
            for u in c["units"]:
                for k in u["cards"]:
                    ask = [words_of(a, same) for a in k["ask"]]
                    name = set(words_of(k["title"]["en"] + " " + k["title"]["hi"], same)).union(*ask)
                    cards.append({"cls": c["cls"], "unit": u["id"], "card": k, "ask": ask, "name": name})
        self._df = {}  # the search index is built when the first question needs it
        self.data, self._cards, self._same = data, cards, same
        self._stop = {x[0] for x in (words_of(w, same) for w in data.get("stop", [])) if len(x) == 1}

    @property
    def version(self) -> str:
        return str(self.data.get("version") or "")

    def save(self, data: dict) -> bool:
        """Use a downloaded syllabus from now on. False (and nothing changes) when it is not newer, or broken."""
        with self._lock:
            bad = problems(data)
            if bad:
                self.log(f"syllabus: downloaded file not used ({bad[0]})")
                return False
            if version_key(data["version"]) <= version_key(self.version):
                return False
            if self.saved:
                tmp = self.saved.with_suffix(".tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.saved)
            self._use(data)
            self._index()
            return True

    def lessons_by_class(self) -> dict[int, list[str]]:
        """Every topic is a lesson, and every chapter ends with its test (the same ids as level() in syllabus.js)."""
        return {c["cls"]: [i for u in c["units"] for i in [*(k["id"] for k in u["cards"]), u["id"] + "_test"]]
                for c in self.data["classes"]}

    def match(self, question: str, cls: int = 0) -> dict | None:
        """{'card', 'cls', 'unit', 'own', 'full', 'phrase'} or None. own: the student's class; full: the whole
        question is about this card; phrase: how many important words its best phrase has."""
        words = words_of(question, self._same)
        content = {i for i, w in enumerate(words) if w not in self._stop and not (w.isdigit() and len(w) <= 2)}
        if not content:
            return None
        best, best_key = None, None
        for order, c in enumerate(self._cards):
            if c["name"].isdisjoint(words):
                continue
            hit: set[int] = set()
            phrase = longest = 0
            for ask in c["ask"]:
                n = len(ask)
                for i in range(len(words) - n + 1):
                    if words[i:i + n] == ask:
                        got = content.intersection(range(i, i + n))
                        hit |= got
                        phrase, longest = max(phrase, len(got)), max(longest, n)
            if not hit:
                continue
            cover = len(hit) / len(content)
            if cover < 0.6 and not (phrase >= 2 and cover >= 0.4):
                continue  # one word in a long question about something else
            own = bool(cls) and c["cls"] == cls
            score = 10 * cover + phrase + 0.1 * longest + (3 if own else 0) - (0.5 * abs(c["cls"] - cls) if cls else 0)
            key = (round(score, 6), -order)
            if best_key is None or key > best_key:
                best_key = key
                best = {"card": c["card"], "cls": c["cls"], "unit": c["unit"], "own": own,
                        "full": len(hit) == len(content), "phrase": phrase,
                        "asked": [words[i] for i in sorted(hit)]}
        return best

    def _index(self) -> None:
        df: dict[str, int] = {}
        for c in self._cards:
            c["chunks"] = [(x, set(words_of(x["en"] + " " + x["hi"], self._same))) for x in _chunks(c["card"])]
            tf: dict[str, int] = {}
            for w in [*c["name"], *c["name"], *(w for _, ws in c["chunks"] for w in ws)]:  # the topic's own name counts double
                tf[w] = tf.get(w, 0) + 1
            for w in tf:
                df[w] = df.get(w, 0) + 1
            c["tf"], c["len"] = tf, sum(tf.values())
        self._avg = sum(c["len"] for c in self._cards) / max(1, len(self._cards))
        self._df = df

    def warm_up(self) -> None:
        """Build the search index (about half a second) before the first question needs it."""
        with self._lock:
            if not self._df and self._cards:
                self._index()

    def search(self, question: str, cls: int = 0, n: int = 3) -> list[dict]:
        """The topics that best fit a question (BM25, the student's class first), best first:
        [{'card', 'cls', 'unit', 'own', 'cover', 'best': [texts], 'hits'}]. cover: how much of the question's meaning
        is in the topic (0 to 1, rare words count more); best: its sentences that fit best; hits: how many of the
        question's words the first of them has. Only topics the question names: a word in passing is not enough."""
        words = [w for w in dict.fromkeys(words_of(question, self._same)) if w not in self._stop and not (w.isdigit() and len(w) <= 2)]
        if not words or not self._cards:
            return []
        self.warm_up()
        with self._lock:  # a download may replace the notes while we search
            cards, df, avg = self._cards, self._df, self._avg
        total = len(cards)
        idf = {w: math.log(1 + (total - df.get(w, 0) + 0.5) / (df.get(w, 0) + 0.5)) for w in words}
        whole = sum(idf.values())
        found = []
        for order, c in enumerate(cards):
            hit = [w for w in words if w in c["tf"]]
            if not any(w in c["name"] for w in hit):
                continue
            score = sum(idf[w] * c["tf"][w] * 2.2 / (c["tf"][w] + 1.2 * (0.25 + 0.75 * c["len"] / avg)) for w in hit)
            far = c["cls"] - cls if cls else 0
            score *= 1.6 if cls and far == 0 else 1 - 0.06 * far if far > 0 else 1 + 0.03 * far
            found.append((-round(score, 6), order, c, sum(idf[w] for w in hit) / whole))
        found.sort(key=lambda f: f[:2])
        out = []
        for _, _, c, cover in found[:n]:
            rank = sorted(((-round(sum(idf[w] for w in words if w in ws), 6), i) for i, (_, ws) in enumerate(c["chunks"])))
            out.append({"card": c["card"], "cls": c["cls"], "unit": c["unit"], "own": bool(cls) and c["cls"] == cls,
                        "cover": round(cover, 6), "best": [c["chunks"][i][0] for s, i in rank[:3] if s < 0],
                        "hits": sum(w in c["chunks"][rank[0][1]][1] for w in words), "named": sum(w in c["name"] for w in words),
                        "asked": words})
        return out

    def from_notes(self, question: str, cls: int = 0, least: float = 0.7) -> dict | None:
        """An answer in the notes' own words, only when one sentence clearly fits the question. Else None.
        least: how much of the question must be in the topic."""
        found = self.search(question, cls, 1)
        if not found or found[0]["cover"] < least or found[0]["hits"] < 2:
            return None
        f = found[0]
        return self._note(f, f["best"][0])

    def specific(self, question: str, cls: int, topic: dict | None = None, loose: bool = False, laptop: bool = False) -> dict | None:
        """A question that names a topic of the student's own class and something in it ("html mein image kaise lagate
        hain"): every important word is in that topic's notes. It is more exact than a general laptop answer.
        topic: what match() found. loose: there is only a general answer ("what is RAM"), so the one sentence of the
        class notes that fits the question best is used when at least half of the question is there. laptop: there is a laptop-help answer, and "how do I save my file in a
        pen drive" needs those steps and not the theory, unless the question is clearly about the topic."""
        if not cls:
            return None
        need = 3 if laptop and _HOW_TO.search(question.lower()) else 2
        found = [f for f in self.search(question, cls, 6) if f["own"] and f["cover"] >= 0.99 and f["named"] >= need]
        if not found:
            f = next((x for x in self.search(question, cls, 1) if loose and x["own"] and x["cover"] >= 0.5 and x["hits"] >= 2), None)
            return self._note(f, f["best"][0]) if f else None
        f = next((x for x in found if topic and topic["card"] is x["card"]), found[0])
        return self._note(f, told(f["card"], f["asked"], self._same))

    @staticmethod
    def _note(f: dict, text: dict) -> dict:
        k = f["card"]
        return {"text": text, "source": "syllabus", "id": "syl:" + k["id"], "cls": f["cls"], "alts": [],
                "show": {"lesson": k["id"]}, "simple": k["simple"], "example": k["example"]}

    def answer(self, m: dict, cls: int = 0) -> dict:
        """The answer Didi gives for a match, at the level of the student's class."""
        k, text = m["card"], told(m["card"], m.get("asked", []), self._same)
        if cls and m["cls"] > cls:  # a topic of a higher class: short, and say when it comes
            one = asked_sentence(text, m.get("asked", []), self._same)
            text = {"en": f"You will study this in Class {m['cls']}. For now: {one['en']}",
                    "hi": f"यह तुम कक्षा {m['cls']} में पढ़ोगे। अभी इतना जान लो: {one['hi']}"}
        return {"text": text, "source": "syllabus", "id": "syl:" + k["id"], "cls": m["cls"], "alts": [],
                "show": {"lesson": k["id"]}, "simple": k["simple"], "example": k["example"]}
