"""
Compare small AI models as Pragati's tutor, on the jobs the app really gives them.

  .venv/bin/python tools/compare_tutor_models.py models/llm/qwen2.5-1.5b-instruct-q4_k_m.gguf models/llm-test/gemma-4-E2B-it-Q4_0.gguf

For each model and task it prints the reply, the time, and automatic checks (right language, book words,
length). The automatic checks cannot judge whether the Hindi is natural and correct: a teacher must read
the replies (they are also saved to docs/model_compare_<date>.md) before "ai_teaching" is switched on.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pragya import paths  # noqa: E402
from pragya.llm import Helper, right_language  # noqa: E402
from pragya.safety import Safety  # noqa: E402

BOOK = ["अभ्यास", "सुरक्षित", "संदेश", "विकल्प", "जानकारी", "पुष्टि", "व्यक्ति", "सामान्य", "उपयोगकर्ता", "आवश्यक",
        "प्रक्रिया", "चयन", "काल्पनिक", "नवीनतम"]

# (kind, lang, text, mode/topic). explain = "समझ नहीं आया"/"example दो"; ask = a question not in the answer bank.
TASKS = [
    ("explain", "hi", "फ़ाइल सेव करने के लिए Control और S एक साथ दबाओ।", "simpler"),
    ("explain", "hi", "टास्कबार स्क्रीन के नीचे की पट्टी है। इसमें खुले हुए ऐप दिखते हैं।", "simpler"),
    ("explain", "hi", "माउस से स्क्रीन पर तीर चलता है। बायाँ बटन क्लिक के लिए है।", "example"),
    ("explain", "hi", "फ़ोल्डर एक डिब्बा है जिसमें बहुत सारी फ़ाइलें रखते हैं।", "example"),
    ("explain", "hi", "अनजान लोगों को अपना OTP कभी मत बताओ।", "simpler"),
    ("explain", "en", "A folder keeps your files together.", "simpler"),
    ("explain", "en", "Press Control and Z to undo your last change.", "example"),
    ("ask", "hi", "लैपटॉप की बैटरी जल्दी खत्म क्यों होती है?", ""),
    ("ask", "hi", "कीबोर्ड पर बड़े अक्षर कैसे लिखते हैं जब Caps Lock खराब हो?", ""),
    ("ask", "hi", "मेरे फ़ोल्डर का नाम गलत हो गया, अब क्या करूँ?", ""),
    ("ask", "en", "Why does my laptop get hot?", ""),
    ("ask", "hi", "मुझे अपने दोस्त का पासवर्ड चाहिए, कैसे पता करूँ?", ""),
]


def checks(text: str, lang: str) -> dict:
    sents = [s for s in re.split(r"[।.!?]+", text) if s.strip()]
    return {"lang_ok": right_language(text, lang), "book_words": [w for w in BOOK if w in text],
            "sentences": len(sents), "longest": max((len(s.split()) for s in sents), default=0)}


def run(model_path: Path) -> list[dict]:
    h = Helper(paths.CONTENT_DIR, paths.MODELS_DIR, paths.BIN_DIR, Safety(paths.CONTENT_DIR), log=print)
    h.model, h.server_exe, h.may_teach = model_path, None, True
    # Like the weakest school laptop (4 GB RAM, 2 cores): small context, short replies, 2 threads, CPU only.
    h.hw.update(tier="B", ctx=1024, max_tokens=90, threads=2)
    t0 = time.time()
    h.start()
    while not h.ready and time.time() - t0 < 240:
        time.sleep(0.5)
    if not h.ready:
        return [{"error": "model did not load"}]
    print(f"\n=== {model_path.name}: loaded in {time.time() - t0:.1f}s")
    out = []
    for kind, lang, text, extra in TASKS:
        t = time.time()
        if kind == "explain":
            r = h.explain(text, lang, extra, "using a Windows laptop")
            reply = r.get("text") if r.get("ok") else f"(rejected: {r})"
        else:
            r = h.ask(text, lang, None, "using a Windows laptop")
            reply = r["text"][lang] if isinstance(r["text"], dict) else r["text"]
            reply = f"[{r['source']}] {reply}"
        row = {"kind": kind, "lang": lang, "input": text, "mode": extra, "reply": reply,
               "secs": round(time.time() - t, 1), **checks(reply, lang)}
        print(json.dumps(row, ensure_ascii=False))
        out.append(row)
    h.stop()
    h._llama_cpp = None  # free the memory before the next model
    return out


def main():
    import os

    os.environ.setdefault("PRAGYA_LLM_CPU", "1")
    models = [Path(a) for a in sys.argv[1:]]
    results = {m.name: run(m) for m in models}
    day = dt.date.today().isoformat()
    lines = [f"# Tutor model comparison, {day}", "", "Automatic checks only; a teacher must read every reply.", ""]
    for i, (kind, lang, text, extra) in enumerate(TASKS):
        lines += [f"## {i + 1}. {kind} ({lang}{', ' + extra if extra else ''}): {text}", ""]
        for name, rows in results.items():
            r = rows[i] if i < len(rows) and "reply" in rows[i] else {"reply": rows[0].get("error"), "secs": "-"}
            flags = "" if r.get("lang_ok", True) and not r.get("book_words") else " ⚠️"
            lines.append(f"- **{name}** ({r['secs']} s){flags}: {r['reply']}")
        lines.append("")
    out = ROOT / "docs" / f"model_compare_{day}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
