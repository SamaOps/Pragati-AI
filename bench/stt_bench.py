#!/usr/bin/env python3
"""
Pragya AI - speech-to-text benchmark (offline).

Put test clips in a folder as pairs:
    clip01.wav  +  clip01.txt   (what the student actually said, word for word)
WAV must be 16 kHz mono 16-bit (convert with: ffmpeg -i in.m4a -ar 16000 -ac 1 clip01.wav).

Engines (install only the ones you test; all run offline once models are on disk):
    pip install faster-whisper     -> --engine whisper --model C:\\pragya\\models\\faster-whisper-base.en
    pip install vosk               -> --engine vosk    --model C:\\pragya\\models\\vosk-model-small-en-in-0.4
    pip install sherpa-onnx        -> use for IndicConformer/other ONNX models (see README)

Reports per clip: seconds to transcribe, real-time factor (RTF, lower is faster),
word error rate (WER), and skipped words (for read-aloud lesson B1).

Example:
    python stt_bench.py --engine whisper --model C:\\pragya\\models\\faster-whisper-base.en --clips clips\\en
    python stt_bench.py --engine vosk --model C:\\pragya\\models\\vosk-model-small-hi-0.22 --clips clips\\hi
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import time
import wave
from pathlib import Path

# Keeps disfluencies so grammar mistakes survive transcription (see design doc §4.1).
WHISPER_PROMPT = "Umm, so, I am, uh, studying in class 11. My name is, er, Pooja."


def norm_words(s: str) -> list[str]:
    s = s.lower()
    s = re.sub(r"[^\w\s\u0900-\u097F']", " ", s)
    return s.split()


def align(ref: list[str], hyp: list[str]):
    """Word-level Levenshtein alignment. Returns (errors, skipped_ref_words)."""
    n, m = len(ref), len(hyp)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
    # backtrack to find deletions (= words the student skipped)
    i, j, skipped = n, m, []
    while i > 0 or j > 0:
        if i > 0 and j > 0 and d[i][j] == d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            i, j = i - 1, j - 1
        elif i > 0 and d[i][j] == d[i - 1][j] + 1:
            skipped.append(ref[i - 1])
            i -= 1
        else:
            j -= 1
    return d[n][m], list(reversed(skipped))


def wav_seconds(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def make_engine(name: str, model: str, threads: int, language: str):
    if name == "whisper":
        from faster_whisper import WhisperModel
        m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)

        def run(path: Path) -> str:
            segs, _ = m.transcribe(str(path), language=language, beam_size=1,
                                   temperature=0, initial_prompt=WHISPER_PROMPT if language == "en" else None,
                                   vad_filter=True)
            return " ".join(s.text for s in segs)
        return run
    if name == "vosk":
        from vosk import KaldiRecognizer, Model, SetLogLevel
        SetLogLevel(-1)
        m = Model(model)

        def run(path: Path) -> str:
            with wave.open(str(path)) as w:
                rec = KaldiRecognizer(m, w.getframerate())
                rec.SetWords(True)
                while True:
                    data = w.readframes(4000)
                    if not data:
                        break
                    rec.AcceptWaveform(data)
                return json.loads(rec.FinalResult()).get("text", "")
        return run
    raise SystemExit(f"unknown engine {name}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=["whisper", "vosk"], required=True)
    ap.add_argument("--model", required=True, help="local model folder (no downloads)")
    ap.add_argument("--clips", required=True)
    ap.add_argument("--language", default="en", help="en or hi (whisper only)")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "results"))
    args = ap.parse_args()

    t0 = time.perf_counter()
    run = make_engine(args.engine, args.model, args.threads, args.language)
    print(f"model load: {time.perf_counter() - t0:.1f}s")

    rows, tot_err, tot_words = [], 0, 0
    for wav in sorted(Path(args.clips).glob("*.wav")):
        ref_file = wav.with_suffix(".txt")
        ref = ref_file.read_text(encoding="utf-8") if ref_file.exists() else ""
        dur = wav_seconds(wav)
        t = time.perf_counter()
        hyp = run(wav)
        secs = time.perf_counter() - t
        errs, skipped = align(norm_words(ref), norm_words(hyp)) if ref else (0, [])
        n = max(len(norm_words(ref)), 1)
        tot_err += errs
        tot_words += n if ref else 0
        row = {"clip": wav.name, "audio_s": round(dur, 1), "stt_s": round(secs, 2),
               "rtf": round(secs / dur, 2), "wer": f"{100 * errs / n:.0f}%" if ref else "",
               "skipped": " ".join(skipped), "transcript": hyp.strip()}
        rows.append(row)
        print(f"{wav.name:<14} {dur:5.1f}s audio  {secs:5.2f}s STT  RTF {row['rtf']:<5} "
              f"WER {row['wer']:<5} skipped: {row['skipped']}")

    Path(args.out).mkdir(parents=True, exist_ok=True)
    out = Path(args.out) / f"stt_{args.engine}_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["clip"])
        w.writeheader()
        w.writerows(rows)
    if tot_words:
        print(f"\nOverall WER: {100 * tot_err / tot_words:.1f}%   (pilot target: < 25 %)")
    print("Speed target: a 10 s clip transcribed in < 3 s (RTF < 0.3).")
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
