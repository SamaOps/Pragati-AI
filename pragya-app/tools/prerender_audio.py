"""
Pre-record every fixed sentence Pragati says, with the most natural Indian voice you have.

Run once at build time (on any machine, online or offline). The result, ui/audio/<lang>/<key>.wav
plus ui/audio/manifest.json, ships with the app, so children hear a natural voice even on a 4 GB laptop.

Engines (pick one with --engine):
  parler  AI4Bharat Indic Parler-TTS: the most natural Indian voice, steered by the "Pragati didi"
          description in ui/content/voice.json (recommended; GPU or Colab makes it fast)
  kokoro  Kokoro-82M Hindi voice (fast on CPU; same engine as live speech on the laptop)
  sapi    Windows voices (Microsoft Heera en-IN / Kalpana hi-IN, or the Natural voices if installed)
  piper   bin/piper/piper(.exe) with models/tts/<lang>/*.onnx
  custom  any command line, e.g. the AI Labs / AI4Bharat Indic voice:
          --cmd-en "python indic_tts.py --lang en --in {text_file} --out {out}"
          --cmd-hi "python indic_tts.py --lang hi --in {text_file} --out {out}"

Usage:
  python tools/prerender_audio.py --engine parler
  python tools/prerender_audio.py --engine sapi
  python tools/prerender_audio.py --engine custom --cmd-hi "..." --cmd-en "..."
  python tools/prerender_audio.py --list          (only print the sentences)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pragya.textkey import text_key  # noqa: E402

UI = ROOT / "ui"
CONTENT = UI / "content"
OUT = UI / "audio"
# Same cleaning and sentence split as ui/js/voice.js before it looks up audio.
EMOJI = re.compile("[\U0001F000-\U0001FFFF☀-➿]")


def clean(text: str) -> str:
    return EMOJI.sub("", text).strip()


# Same sentence split as P.say() in ui/js/core.js, so a line with a name in it ("Welcome back Riya!
# What do you want to do today?") still plays the second sentence from the natural recording.
SENT = re.compile(r"(?<=[.!?।])\s+")


def sentences(text: str) -> list[str]:
    return [x for x in SENT.split(clean(text)) if x.strip()]


def collect() -> dict[str, set[str]]:
    """Every {en, hi} pair in the content files, plus the fixed lines in the JS screens."""
    found = {"en": set(), "hi": set()}

    def walk(node):
        if isinstance(node, dict):
            if set(node) >= {"en", "hi"} and all(isinstance(node[k], str) for k in ("en", "hi")):
                for k in ("en", "hi"):
                    found[k].add(node[k])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for name in ("curriculum.json", "faq.json", "safety.json", "agent.json", "tech_terms.json"):
        walk(json.loads((CONTENT / name).read_text(encoding="utf-8")))
    # Literal L2("...", "...") / { en: "...", hi: "..." } pairs in the UI scripts.
    pair = re.compile(r'(?:L2\(|\{\s*en:\s*)"((?:[^"\\]|\\.)*)",\s*(?:hi:\s*)?"((?:[^"\\]|\\.)*)"')
    py_pair = re.compile(r'L2\(\s*"((?:[^"\\]|\\.)*)",\s*"((?:[^"\\]|\\.)*)"\s*\)')
    for py in (ROOT / "pragya" / "agent").glob("*.py"):  # fixed lines the desktop agent says
        for en, hi in py_pair.findall(py.read_text(encoding="utf-8")):
            found["en"].add(en)
            found["hi"].add(hi)
    tpl = re.compile(r'L2\(\s*`([^`]*)`,\s*`([^`]*)`')  # L2(`Hi ${name}! ...`, `...`)
    for js in (UI / "js").glob("*.js"):
        src = js.read_text(encoding="utf-8")
        for en, hi in pair.findall(src) + tpl.findall(src):
            found["en"].add(en)
            found["hi"].add(hi)
    out = {}
    for lang, items in found.items():
        keep = set()
        for t in items:
            if not t:
                continue
            whole = clean(t)
            if "{" not in whole and "${" not in whole and len(whole) > 1:
                keep.add(whole)
            for part in sentences(t):  # sentences without a name or number filled in at run time
                if "{" not in part and "$" not in part and len(part) > 1:
                    keep.add(part)
        out[lang] = keep
    return out


VOICE = json.loads((CONTENT / "voice.json").read_text(encoding="utf-8"))
_PARLER = {}


def synth_parler(text: str, lang: str, out: Path, describe: str | None = None):
    """AI4Bharat Indic Parler-TTS (Apache-2.0). Run on a build machine; a GPU makes it much faster.
    pip install git+https://github.com/huggingface/parler-tts.git soundfile"""
    import soundfile as sf
    import torch
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer

    if not _PARLER:
        name = VOICE["prerender"].get("model", "ai4bharat/indic-parler-tts")
        dev = "cuda:0" if torch.cuda.is_available() else "cpu"
        model = ParlerTTSForConditionalGeneration.from_pretrained(name).to(dev)
        _PARLER.update(dev=dev, model=model, tok=AutoTokenizer.from_pretrained(name),
                       dtok=AutoTokenizer.from_pretrained(model.config.text_encoder._name_or_path))
    m = _PARLER
    desc = m["dtok"](describe or VOICE["prerender"]["describe"][lang], return_tensors="pt").to(m["dev"])
    prompt = m["tok"](text, return_tensors="pt").to(m["dev"])
    gen = m["model"].generate(input_ids=desc.input_ids, attention_mask=desc.attention_mask,
                              prompt_input_ids=prompt.input_ids, prompt_attention_mask=prompt.attention_mask)
    sf.write(str(out), gen.cpu().numpy().squeeze(), m["model"].config.sampling_rate)


_KOKORO: dict = {}


def synth_kokoro(text: str, lang: str, out: Path, voice: str | None = None):
    """Kokoro-82M via kokoro-onnx, with models/tts/kokoro/kokoro-v1.0.onnx and voices-v1.0.bin."""
    sys.path.insert(0, str(ROOT))
    from pragya.tts import TTS

    if "tts" not in _KOKORO:  # load the model once, not once per sentence
        _KOKORO["tts"] = TTS(ROOT / "models", ROOT / "bin", {}, log=print, voice=VOICE)
    t = _KOKORO["tts"]
    t.voice = json.loads(json.dumps(VOICE))
    if voice:
        t.voice["live"]["voice"][lang] = voice
    out.write_bytes(t._kokoro_synth(text, lang, 1.0))


def synth_sapi(text: str, lang: str, out: Path, voice: str | None):
    """Windows only: uses System.Speech through PowerShell (no extra installs)."""
    want = voice or ("Kalpana" if lang == "hi" else "Heera")
    ps = (
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$v=$s.GetInstalledVoices()|%{{$_.VoiceInfo}}|?{{$_.Name -like '*{want}*' -or $_.Culture.Name -eq '{'hi-IN' if lang == 'hi' else 'en-IN'}'}}|select -First 1;"
        "if($v){$s.SelectVoice($v.Name)};$s.Rate=-1;"
        f"$s.SetOutputToWaveFile('{out}');$s.Speak([IO.File]::ReadAllText($env:PRAGYA_TXT,[Text.Encoding]::UTF8));$s.Dispose()"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(text)
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, timeout=60,
                       env=dict(os.environ, PRAGYA_TXT=f.name), capture_output=True)
    finally:
        os.unlink(f.name)


def synth_piper(text: str, lang: str, out: Path):
    exe = next((p for p in (ROOT / "bin/piper/piper.exe", ROOT / "bin/piper/piper") if p.is_file()), None)
    voice = next(iter(sorted((ROOT / "models/tts" / lang).glob("*.onnx"))), None)
    if not exe or not voice:
        raise SystemExit(f"Piper or a {lang} voice is missing (bin/piper, models/tts/{lang}/*.onnx)")
    subprocess.run([str(exe), "--model", str(voice), "--output_file", str(out), "--length_scale", "1.1"],
                   input=text.encode("utf-8"), check=True, timeout=60, capture_output=True)


def synth_custom(text: str, lang: str, out: Path, tpl: str):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(text)
    try:
        cmd = tpl.format(text_file=f.name, out=str(out), lang=lang)
        subprocess.run(shlex.split(cmd, posix=os.name != "nt"), check=True, timeout=120, capture_output=True)
    finally:
        os.unlink(f.name)


def to_opus(wav: Path, ogg: Path):
    """Ogg Opus at about 32 kbps: clear speech, about 9x smaller than WAV. Removes the WAV."""
    import numpy as np
    import soundfile as sf

    data, sr = sf.read(str(wav))
    if sr not in (8000, 12000, 16000, 24000, 48000):  # Opus rates; e.g. Parler's 44.1 kHz -> 24 kHz
        n = int(len(data) * 24000 / sr)
        data = np.interp(np.linspace(0, len(data) - 1, n), np.arange(len(data)), data if data.ndim == 1 else data.mean(1))
        sr = 24000
    sf.write(str(ogg), data, sr, format="OGG", subtype="OPUS", compression_level=0.85)
    wav.unlink(missing_ok=True)  # another run may have tidied it already


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", choices=["parler", "kokoro", "sapi", "piper", "custom"])
    ap.add_argument("--langs", default="hi,en")
    ap.add_argument("--voice-en"), ap.add_argument("--voice-hi")
    ap.add_argument("--cmd-en"), ap.add_argument("--cmd-hi")
    ap.add_argument("--force", action="store_true", help="re-record files that already exist")
    ap.add_argument("--redo-mixed", action="store_true",
                    help="re-record Hindi lines that contain English words (after editing ui/content/pronounce.json)")
    ap.add_argument("--prune", action="store_true", help="delete recordings no sentence uses any more")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--format", choices=["ogg", "wav"], default="ogg",
                    help="ogg: Ogg Opus, about 9x smaller (needs: pip install soundfile); wav: as recorded")
    a = ap.parse_args()

    lines = collect()
    if a.list or not a.engine:
        for lang in ("hi", "en"):
            print(f"# {lang}: {len(lines[lang])} sentences")
            for t in sorted(lines[lang]):
                print(f"{text_key(t)}\t{t}")
        return

    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text("utf-8")) if manifest_path.is_file() else {}
    for lang in a.langs.split(","):
        folder = OUT / lang
        folder.mkdir(parents=True, exist_ok=True)
        keys = set()
        todo = sorted(lines[lang])
        for i, text in enumerate(todo, 1):
            key = text_key(text)
            out = folder / f"{key}.wav"
            final = folder / f"{key}.{a.format}"
            redo = a.redo_mixed and lang == "hi" and re.search(r"[A-Za-z]", text)
            if a.force or redo or not final.is_file():
                try:
                    if a.engine == "parler":
                        synth_parler(text, lang, out)
                    elif a.engine == "kokoro":
                        synth_kokoro(text, lang, out)
                    elif a.engine == "sapi":
                        synth_sapi(text, lang, out, getattr(a, f"voice_{lang}"))
                    elif a.engine == "piper":
                        synth_piper(text, lang, out)
                    else:
                        tpl = getattr(a, f"cmd_{lang}")
                        if not tpl:
                            raise SystemExit(f"--cmd-{lang} is required for the custom engine")
                        synth_custom(text, lang, out, tpl)
                except Exception as e:  # noqa: BLE001 - keep going, report at the end
                    print(f"  ! failed: {text[:50]} ({str(e)[:200]})")
                    continue
                if a.format == "ogg":
                    to_opus(out, final)
            if final.is_file() and final.stat().st_size > 500:
                keys.add(key)
            print(f"[{lang} {i}/{len(todo)}] {text[:60]}")
        manifest[lang] = sorted(keys)
        if a.prune:
            old = [f for f in folder.iterdir() if f.suffix in (".ogg", ".wav") and f.stem not in keys]
            for f in old:
                f.unlink()
            print(f"  removed {len(old)} unused {lang} recordings")
    manifest["format"] = a.format  # ui/js/voice.js reads this to pick the file type
    # ui/js/voice.js uses recordings only when they match the live voice, so two voices are never mixed
    vid = {"kokoro": lambda l: "kokoro/" + VOICE["live"]["voice"][l]}.get(a.engine, lambda l: a.engine)
    manifest["voice"] = {**manifest.get("voice", {}), **{l: vid(l) for l in a.langs.split(",")}}
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    print(f"Done. {sum(len(manifest.get(l, [])) for l in ('hi', 'en'))} recordings in {OUT}")


if __name__ == "__main__":
    main()
