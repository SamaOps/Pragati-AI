"""Voice lab: record the same few sentences with every voice that is installed, so the team (and a few
students) can listen side by side and pick Pragati didi's voice. Open ui/voice-lab.html afterwards
(in the app's folder, or with any local web server). The page also plays the Windows voices live.

Usage (build machine; skip engines you have not installed, they are left out):
  python tools/voice_lab.py                       # every engine that works here
  python tools/voice_lab.py --engines kokoro,sapi

Engines and the voices tried:
  parler  AI4Bharat Indic Parler-TTS, three descriptions: "didi" (ui/content/voice.json), calmer, faster
          pip install git+https://github.com/huggingface/parler-tts.git soundfile
  kokoro  Kokoro-82M Hindi voices hf_alpha, hf_beta (female) and hm_omega (male)
          pip install kokoro-onnx soundfile  + models/tts/kokoro/kokoro-v1.0.onnx and voices-v1.0.bin
  piper   the Piper voices in models/tts
  sapi    every Windows voice (Windows only)

When you have picked: put the description or voice name in ui/content/voice.json and run
tools/prerender_audio.py to record every sentence of the app with it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prerender_audio as pr  # noqa: E402

OUT = pr.ROOT / "ui" / "voice-lab"

SAMPLES = {
    "hi": [
        "नमस्ते! मैं प्रगति हूँ, तुम्हारी लैपटॉप सहायक।",
        "शाबाश! तुमने बिल्कुल सही जवाब दिया।",
        "कोई बात नहीं, फिर से कोशिश करो। मैं तुम्हारे साथ हूँ।",
        "अब माउस को धीरे से स्टार्ट बटन पर ले जाओ और क्लिक करो।",
    ],
    "en": [
        "Hello! I am Pragati, your laptop helper.",
        "Well done! That is exactly right.",
        "No problem, try once more. I am right here with you.",
    ],
}

D = pr.VOICE["prerender"]["describe"]
VARIANTS = {
    "parler": [
        ("didi", "Pragati didi (voice.json)", lambda t, l, o: pr.synth_parler(t, l, o)),
        ("calm", "Calmer and slower", lambda t, l, o: pr.synth_parler(t, l, o, D[l].replace("slightly slowly", "slowly and calmly"))),
        ("bright", "Brighter, a little faster", lambda t, l, o: pr.synth_parler(t, l, o, D[l].replace("slightly slowly", "at a lively, moderate pace with a bright smile"))),
    ],
    "kokoro": [
        ("hf_alpha", "Kokoro hf_alpha (female)", lambda t, l, o: pr.synth_kokoro(t, l, o, "hf_alpha")),
        ("hf_beta", "Kokoro hf_beta (female)", lambda t, l, o: pr.synth_kokoro(t, l, o, "hf_beta")),
        ("hm_omega", "Kokoro hm_omega (male)", lambda t, l, o: pr.synth_kokoro(t, l, o, "hm_omega")),
    ],
    "piper": [("default", "Piper (models/tts)", lambda t, l, o: pr.synth_piper(t, l, o))],
}


def sapi_variants():
    """Every installed Windows voice (Windows only; nothing elsewhere)."""
    import subprocess
    ps = ("Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer)"
          ".GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }")
    try:
        names = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                               timeout=30).stdout.split("\n")
    except Exception:
        return []
    names = [n.strip() for n in names if n.strip()]
    return [(f"sapi{i}", n, (lambda name: lambda t, l, o: pr.synth_sapi(t, l, o, name))(n)) for i, n in enumerate(names)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engines", default="parler,kokoro,piper,sapi")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    lab = {"samples": SAMPLES, "voices": []}
    for eng in a.engines.split(","):
        for vid, label, fn in (sapi_variants() if eng == "sapi" else VARIANTS.get(eng, [])):
            files, failed = {}, None
            for lang, texts in SAMPLES.items():
                for i, text in enumerate(texts):
                    out = OUT / f"{eng}-{vid}-{lang}{i}.wav"
                    try:
                        fn(text, lang, out)
                        files[f"{lang}{i}"] = out.name
                    except (Exception, SystemExit) as e:  # engine missing, model missing, language not supported
                        failed = f"{type(e).__name__}: {e}"
                        out.unlink(missing_ok=True)
                        if not files:
                            break
                if failed and not files:
                    break
            if files:
                lab["voices"].append({"engine": eng, "id": vid, "label": label, "files": files})
                print(f"  ok   {eng}/{vid}: {len(files)} samples")
            else:
                print(f"  skip {eng}/{vid}: {failed}")
    (OUT / "lab.json").write_text(json.dumps(lab, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Wrote {OUT / 'lab.json'} with {len(lab['voices'])} voices. Open ui/voice-lab.html to listen.")


if __name__ == "__main__":
    main()
