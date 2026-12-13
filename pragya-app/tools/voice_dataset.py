"""
Make the recording script for training Computer Didi's own voice (one Indian woman, Hindi + Hinglish + Indian English).

Collects every line didi says (lessons, answers, desktop helper, screens, everyday talk in chat.json), splits
them into sentences, and writes:
  voice-training/script_hi.csv   id,text,seconds,voice_text   Hindi and Hinglish lines (read in Hindi)
  voice-training/script_en.csv   id,text,seconds,voice_text   Indian English lines
  voice-training/metadata.csv    id|voice_text                 Piper / LJSpeech format, filled in as clips are recorded
  voice-training/coverage.txt    how many sentences, minutes, words and letters the script covers

The voice actor reads each line into voice-training/wavs/<id>.wav (22050 Hz mono). Then follow
docs/VOICE_TRAINING.md to fine-tune the Piper voice and drop it into the app.

Usage:
  python tools/voice_dataset.py                  (all lines)
  python tools/voice_dataset.py --max-minutes 150   (a balanced first set of about 2.5 hours)
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from prerender_audio import clean, collect, sentences  # noqa: E402
from pragya.tts import speakable_hindi  # noqa: E402

CONTENT = ROOT / "ui" / "content"
OUT = ROOT / "voice-training"
NAMES = ["Riya", "Aman", "Pooja", "Rahul"]  # {name} in lines: the actor reads a few common names
DEVA = re.compile(r"[ऀ-ॿ]")
WORD = re.compile("[\\w\u0900-\u0963\u0966-\u097F]+")  # Hindi vowel signs are part of the word
CHARS_PER_SECOND = {"hi": 12.0, "en": 14.0}  # calm, unhurried reading speed


def chat_lines() -> dict[str, set[str]]:
    """Everyday talk (chat.json): every reply variant, with names and goals filled in."""
    d = json.loads((CONTENT / "chat.json").read_text(encoding="utf-8"))
    out = {"hi": set(), "en": set()}
    says = []
    for m in d.get("moments", []):
        says += [m.get("say"), m.get("say_noname")]
    for f in d.get("follow", {}).values():
        says += [a.get("say") for a in f.get("answers", [])] + [f.get("else")]
    goals = d.get("goals") or [{"hi": "", "en": ""}]
    extra = [d.get("mentor"), d.get("stuck_mentor")] + goals
    for i, say in enumerate(s for s in says if s):
        for lang in ("hi", "en"):
            for line in say.get(lang, []):
                line = line.replace("{name}", NAMES[i % len(NAMES)]).replace("{goal}", goals[i % len(goals)].get(lang, ""))
                out[lang].add(line)
    for e in extra:
        if e:
            for lang in ("hi", "en"):
                out[lang].add(e.get(lang, ""))
    return out


def gather() -> dict[str, list[str]]:
    found = collect()
    talk = chat_lines()
    out = {}
    for lang in ("hi", "en"):
        seen, keep = set(), []
        for text in sorted(found.get(lang, set()) | talk[lang]):
            for s in sentences(clean(text)) or [clean(text)]:
                s = s.strip()
                if len(s) < 3 or "{" in s or "$" in s:
                    continue
                if lang == "hi" and not DEVA.search(s):  # an English line that sat in a Hindi field
                    continue
                if s not in seen:
                    seen.add(s)
                    keep.append(s)
        out[lang] = keep
    return out


def pick(lines: list[str], lang: str, max_seconds: float) -> list[str]:
    """A first set that covers as many different words as possible within the time."""
    chosen, words, total = [], set(), 0.0
    pool = list(lines)
    while pool and total < max_seconds:
        def gain(s):
            new = set(WORD.findall(s.lower())) - words
            return len(new) / max(1.0, len(s) / CHARS_PER_SECOND[lang])
        pool.sort(key=gain, reverse=True)
        s = pool.pop(0)
        chosen.append(s)
        words |= set(WORD.findall(s.lower()))
        total += len(s) / CHARS_PER_SECOND[lang]
    return chosen


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--max-minutes", type=float, default=0, help="total reading time to aim for (0 = every line)")
    ap.add_argument("--english-share", type=float, default=0.3, help="part of the time for English lines")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    lines = gather()
    if a.max_minutes:
        secs = a.max_minutes * 60
        lines = {"hi": pick(lines["hi"], "hi", secs * (1 - a.english_share)),
                 "en": pick(lines["en"], "en", secs * a.english_share)}
    a.out.mkdir(parents=True, exist_ok=True)
    report = []
    for lang in ("hi", "en"):
        rows = [(f"didi_{lang}_{i:05d}", s, round(len(s) / CHARS_PER_SECOND[lang], 1)) for i, s in enumerate(lines[lang], 1)]
        with open(a.out / f"script_{lang}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            # text: what the actor reads. voice_text: what the voice is given in the app (English words inside
            # Hindi respelled in Devanagari, ui/content/pronounce.json), so train on voice_text.
            w.writerow(["id", "text", "seconds", "voice_text"])
            w.writerows([(i, t, sec, speakable_hindi(t) if lang == "hi" else t) for i, t, sec in rows])
        mins = sum(r[2] for r in rows) / 60
        words = {x for _, s, _ in rows for x in WORD.findall(s.lower())}
        letters = {ch for _, s, _ in rows for ch in s if DEVA.match(ch)} if lang == "hi" else set()
        report.append(f"{lang}: {len(rows)} sentences, about {mins:.0f} minutes of reading, {len(words)} different words"
                      + (f", {len(letters)} different Devanagari letters and signs" if lang == "hi" else ""))
    meta = a.out / "metadata.csv"
    if not meta.exists():  # filled in by the recording team: id|text for each clip that was recorded well
        meta.write_text("", encoding="utf-8")
    (a.out / "coverage.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    print(f"Written to {a.out}. Next: docs/VOICE_TRAINING.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
