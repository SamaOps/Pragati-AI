"""
Live text-to-speech with Indian-accented Hindi + English (Hinglish) support.

Pragati has one voice persona (ui/content/voice.json): "Pragati didi", a warm, friendly young Indian
woman. Fixed sentences are pre-recorded at build time (see tools/prerender_audio.py).
Live speech uses, in order:
  1. a custom command from pragya.config.json ("tts_command"), e.g. AI4Bharat Indic-Parler-TTS
  2. Piper with Indian voices (models/tts/hi_IN or hi, models/tts/en_IN or en)
     — if both hi_IN and en_IN Piper voices are present, Hinglish sentences switch cleanly per script!
  3. Kokoro-82M (Apache-2.0, CPU-friendly on 4 GB laptops), Hindi voice hf_alpha.
     Hindi sentences are spoken as ONE piece: English words in them are first respelled in
     Devanagari from ui/content/pronounce.json (Control -> कंट्रोल), so they sound like an Indian
     teacher says them, and the language-switch marks the phonemizer adds ("(en)", "(hi)") are
     removed so they are never spoken. English sentences use lang 'en-gb' (voice.json).
  4. Windows SAPI fallback (Swara / Kalpana for hi-IN, Neerja / Heera for en-IN).
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import shlex
import subprocess
import tempfile
import threading
import wave
from pathlib import Path

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_DEVA_RE = re.compile(r"([\u0900-\u097F]+(?:\s+[\u0900-\u097F]+)*)")


def load_voice(content_dir: Path) -> dict:
    try:
        return json.loads((Path(content_dir) / "voice.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def split_script_segments(text: str, default_lang: str = "en") -> list[tuple[str, str]]:
    """Split mixed Hinglish text into [(segment_text, 'hi'|'en'), ...] by Devanagari vs Latin script."""
    text = " ".join((text or "").split())
    if not text:
        return []
    parts = _DEVA_RE.split(text)
    segments: list[tuple[str, str]] = []
    for part in parts:
        chunk = part.strip()
        if not chunk:
            continue
        is_deva = bool(re.search(r"[\u0900-\u097F]", chunk))
        seg_lang = "hi" if is_deva else ("en" if re.search(r"[A-Za-z]", chunk) else default_lang)
        if segments and segments[-1][1] == seg_lang:
            segments[-1] = (segments[-1][0] + " " + chunk, seg_lang)
        else:
            segments.append((chunk, seg_lang))
    return segments or [(text, default_lang)]


_PRON: dict | None = None
_SWITCH_MARK = re.compile(r"\((?:[a-z]{2,3}(?:-[a-z0-9]+)?)\)")


def _pronounce() -> dict:
    global _PRON
    if _PRON is None:
        from . import paths

        try:
            d = json.loads((paths.CONTENT_DIR / "pronounce.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            d = {}
        words = {k.lower(): v for k, v in (d.get("words") or {}).items()}
        rx = re.compile(r"(?<![A-Za-z])(" + "|".join(re.escape(k) for k in sorted(words, key=len, reverse=True)) + r")(?![A-Za-z])",
                        re.I) if words else None
        _PRON = {"words": words, "rx": rx, "letters": d.get("letters") or {}}
    return _PRON


def speakable_hindi(text: str) -> str:
    """Respell the English words in a Hindi sentence in Devanagari, for the voice only."""
    text = text.replace("«", "").replace("»", "")  # English-voice marks (ui/js/voice.js); this voice reads it all
    if not re.search(r"[A-Za-z]", text):
        return text
    pr = _pronounce()
    text = re.sub(r"(?<=[A-Za-z])\.(?=[A-Za-z])", " डॉट ", text)  # learn.pragati -> लर्न डॉट प्रगति
    if pr["rx"] is not None:
        text = pr["rx"].sub(lambda m: pr["words"][m.group(1).lower()], text)
    from .translit import names_in_hindi
    text = names_in_hindi(text)  # a child's name typed in English: "शाबाश, Aman!" -> "शाबाश, अमन!"
    if pr["letters"]:  # single letters left over: "A" -> "ए"
        text = re.sub(r"(?<![A-Za-z])([A-Za-z])(?![A-Za-z'])", lambda m: pr["letters"].get(m.group(1).lower(), m.group(1)), text)
    return text


def _normalize_for_indian_tts(text: str, lang: str) -> str:
    """Make English words, acronyms and shortcuts sound natural in an Indian teacher voice."""
    if lang == "hi":
        text = speakable_hindi(text)
    else:
        text = re.sub(r"\bAI\b", "A I", text)
        text = re.sub(r"\bCtrl\b", "Control", text, flags=re.I)
        text = re.sub(r"\bURL\b", "U R L", text)
    return text
def wav_bytes(samples, rate: int) -> bytes:
    import numpy as np

    pcm = (np.clip(np.asarray(samples, dtype="float32"), -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes(pcm)
    return buf.getvalue()


class TTS:
    def __init__(self, models_dir: Path, bin_dir: Path, config: dict | None = None, log=print, voice: dict | None = None):
        self.log = log
        self.cfg = config or {}
        self.voice = voice or {}
        self.models_dir = Path(models_dir)
        self.piper_exe = self._find_piper(Path(bin_dir))
        self.voices = {
            "en": self._find_voice(self.models_dir / "tts" / "en_IN")
            or self._find_voice(self.models_dir / "tts" / "en"),
            "hi": self._find_voice(self.models_dir / "tts" / "hi_IN")
            or self._find_voice(self.models_dir / "tts" / "hi"),
        }
        kdir = self.models_dir / "tts" / "kokoro"
        model = next(
            (kdir / n for n in ("kokoro-v1.0.onnx", "kokoro-v1.0.int8.onnx") if (kdir / n).is_file()),
            kdir / "kokoro-v1.0.onnx",
        )
        self.kokoro_files = (model, kdir / "voices-v1.0.bin")
        self._kokoro = None
        self._kokoro_ok = all(p.is_file() for p in self.kokoro_files)
        self._lock = threading.Lock()

    @staticmethod
    def _find_piper(bin_dir: Path) -> Path | None:
        for p in (bin_dir / "piper" / "piper.exe", bin_dir / "piper" / "piper", bin_dir / "piper.exe"):
            if p.is_file():
                return p
        return None

    @staticmethod
    def _find_voice(folder: Path) -> Path | None:
        if folder.is_dir():
            for f in sorted(folder.glob("*.onnx")):
                if not f.name.startswith(".") and Path(str(f) + ".json").is_file():  # not Mac "._voice.onnx"
                    return f
        return None

    def _command(self, lang: str) -> str | None:
        return (self.cfg.get("tts_command") or {}).get(lang) or None

    def engine_for(self, lang: str) -> str | None:
        if self._command(lang):
            return "command"
        # Prefer dedicated Indian Piper voices if installed for this language, else Kokoro
        if self.piper_exe and self.voices.get(lang):
            return "piper"
        if self._kokoro_ok:
            return "kokoro"
        return None

    def capabilities(self) -> dict:
        return {
            "engine_langs": [l for l in ("en", "hi") if self.engine_for(l)],
            "engines": {l: self.engine_for(l) for l in ("en", "hi")},
            "voice_id": {l: self.voice_id(l) for l in ("en", "hi")},
            "browser": self.voice.get("browser", {}),
        }

    def voice_id(self, lang: str) -> str | None:
        """Which voice speaks this language live, e.g. 'kokoro/hf_alpha'."""
        eng = self.engine_for(lang)
        if eng == "kokoro":
            return "kokoro/" + ((self.voice.get("live", {}).get("voice") or {}).get(lang, "hf_alpha"))
        if eng == "piper":
            return "piper/" + Path(self.voices[lang]).stem
        return eng

    # ------------------------------------------------------------ engines
    def _kokoro_synth(self, text: str, lang: str, rate: float) -> bytes:
        import numpy as np

        if self._kokoro is None:
            from kokoro_onnx import Kokoro

            self._kokoro = Kokoro(str(self.kokoro_files[0]), str(self.kokoro_files[1]))

        live = self.voice.get("live", {})
        speed = float(live.get("speed", 0.92)) * max(0.6, min(rate, 1.2))
        if lang == "hi":
            # One piece, so the sentence keeps its tune. English words were respelled in Devanagari;
            # any left over are said in English, without the "(en)"/"(hi)" marks being spoken.
            name = (live.get("voice") or {}).get("hi", "hf_alpha")
            code = (live.get("lang") or {}).get("hi", "hi")
            said = speakable_hindi(text).replace("।", ".").replace("॥", ".")  # danda = full stop, so she pauses
            phonemes = _SWITCH_MARK.sub("", self._kokoro.tokenizer.phonemize(said, code))
            samples, sr = self._kokoro.create(phonemes, voice=name, speed=speed, is_phonemes=True)
            return wav_bytes(np.asarray(samples, dtype="float32"), sr)
        segments = split_script_segments(text, default_lang=lang)
        chunks = []
        sr_out = 24000
        for idx, (seg_text, seg_lang) in enumerate(segments):
            name = (live.get("voice") or {}).get(seg_lang, "hf_alpha")
            default_code = "hi" if seg_lang == "hi" else "en-gb"
            code = (live.get("lang") or {}).get(seg_lang, default_code)
            samples, sr = self._kokoro.create(seg_text, voice=name, speed=speed, lang=code)
            sr_out = sr
            chunks.append(np.asarray(samples, dtype="float32"))
            if idx < len(segments) - 1:
                chunks.append(np.zeros(int(sr * 0.04), dtype="float32"))

        combined = np.concatenate(chunks) if chunks else np.zeros(1, dtype="float32")
        return wav_bytes(combined, sr_out)

    def synth(self, text: str, lang: str, rate: float = 1.0) -> dict:
        """Returns {'ok': True, 'audio': 'data:audio/wav;base64,...'} or {'ok': False}."""
        text = _normalize_for_indian_tts(" ".join((text or "").split())[:600], lang)
        engine = self.engine_for(lang)
        if not text or not engine:
            return {"ok": False}
        with self._lock, tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.wav"
            try:
                if engine == "command":
                    txt_file = Path(tmp) / "in.txt"
                    txt_file.write_text(text, encoding="utf-8")
                    cmd = self._command(lang).format(text_file=str(txt_file), out=str(out), lang=lang)
                    subprocess.run(
                        shlex.split(cmd, posix=os.name != "nt"),
                        check=True,
                        timeout=30,
                        creationflags=NO_WINDOW,
                        capture_output=True,
                    )
                    data = out.read_bytes()
                elif engine == "kokoro":
                    data = self._kokoro_synth(text, lang, rate)
                else:
                    subprocess.run(
                        [
                            str(self.piper_exe),
                            "--model", str(self.voices[lang]),
                            "--output_file", str(out),
                            "--length_scale", f"{1.08 / max(rate, 0.5):.2f}",
                        ],
                        input=text.encode("utf-8"),
                        check=True,
                        timeout=30,
                        creationflags=NO_WINDOW,
                        capture_output=True,
                    )
                    data = out.read_bytes()
                return {"ok": True, "audio": "data:audio/wav;base64," + base64.b64encode(data).decode()}
            except Exception as e:  # noqa: BLE001 - any engine failure falls back to Windows voices
                self.log(f"tts {engine}: failed ({e})")
                if engine == "kokoro":
                    self._kokoro_ok = False
                return {"ok": False}


def load_config(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}
