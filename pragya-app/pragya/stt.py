"""
Dual-engine offline speech-to-text with adaptive VAD and wake word ("Pragati" / "Pragati").

Engines (in priority order per task):
  1. Whisper (faster-whisper CTranslate2 int8 CPU, or whisper.cpp CLI)
     - Used for free speech, Hinglish voice commands ("agent"), and B2/B3 spoken English.
     - Handles Indian-accented English, Hindi, and code-switched Hinglish naturally.
  2. Vosk (vosk-model-small-en-in-0.4 + vosk-model-small-hi-0.22)
     - Used for B1 read-aloud (literal transcript + per-word confidence, never "fixes" skipped words),
       fixed-grammar command lists, ultra-low-CPU wake word, and automatic fallback when Whisper is absent.

One background thread owns the microphone. Modes:
  idle   - microphone closed
  wake   - listening only for the wake word (small grammar, very cheap)
  listen - one request: record with VAD end-of-speech detection, then transcribe
"""
from __future__ import annotations

import io
import json
import math
import queue
import re
import unicodedata
import struct
import subprocess
import tempfile
import threading
import time
import wave
from concurrent.futures import Future
from pathlib import Path
from typing import Callable

SAMPLE_RATE = 16000
BLOCK_FRAMES = 4000  # 250 ms at 16 kHz

DISFLUENCY_PROMPT = (
    "Umm, so, I am, uh, studying in class 11, and I like to learn computer skills."
)
AGENT_PROMPT = (
    "Pragati, notepad kholo, folder kaise banate hain, volume badhao, battery kitni hai, open paint."
)
# Whisper writes what it expects: a Devanagari hint list keeps Hindi in Hindi script and spelled our way.
# Whisper writes what it expects: a Devanagari hint list keeps Hindi in Hindi script and spelled our way.
# A plain word list only: a sentence in the hint gets copied into what the child said ("वाई-प्रगति").
# Spelling hints only. No greeting: "कंप्यूटर दीदी, नमस्ते" here made Whisper "hear" a greeting in plain noise.
HINDI_PROMPT = "पाइथन, कंप्यूटर, फ़ोल्डर, नोटपैड, इंटरनेट, ब्राउज़र, वाईफाई, पासवर्ड, माउस।"
ENGLISH_PROMPT = "Python, computer, folder, notepad, internet, browser, wifi, password, mouse."
FREE_MODES = ("agent", "free", "auto")


_LOOP = re.compile(r"(.{1,4}?)\1{3,}")


def cut_loop(text: str) -> str:
    """Whisper stuck on one sound ("हुटौटौटौटौ…"): keep what came before the loop."""
    m = _LOOP.search(text or "")
    return (text[:m.start()] + m.group(1)).strip(" ,") if m else (text or "")


def skeleton(text: str) -> str:
    """Consonants only (Devanagari and Latin): "मैई कंप्यूटर" and "मैं कंप्यूटर" look the same, as they sound."""
    t = (text or "").lower()
    return "".join(c for c in t if "\u0915" <= c <= "\u0939" or "\u0958" <= c <= "\u095f" or c in "bcdfghjklmnpqrstvwxyz")


_NUKTA = str.maketrans({"\u0958": "क", "\u0959": "ख", "\u095a": "ग", "\u095b": "ज", "\u095c": "ड", "\u095d": "ढ",
                        "\u095e": "फ", "\u095f": "य"})


def _hint_key(word: str) -> str:
    return skeleton(unicodedata.normalize("NFC", word)).translate(_NUKTA)


_HINT_KEYS = {k for k in (_hint_key(w) for w in re.split(r"[,।.\s]+", HINDI_PROMPT + " " + ENGLISH_PROMPT)) if len(k) >= 3}


def _garbled_hint(word: str) -> bool:
    """A broken copy of a hint word ("आप्यूटर", "प्यूटर" for कंप्यूटर; "फ़ोल्ड" for फ़ोल्डर; "ब्राउगे" for ब्राउज़र).
    Clear speech gives the whole word; a broken one is Whisper guessing its hints in noise."""
    k = _hint_key(word)
    if len(k) < 3 or k in _HINT_KEYS:
        return False
    return any(k in h or h[-3:] in k or k[:3] == h[:3] for h in _HINT_KEYS)


def garbled_hints(text: str) -> bool:
    """Two or more broken hint words: noise, not a child (seen 64 times in a week of real classrooms, Dec 2026,
    e.g. "अप्यूटर, सबसे नीचे लाइन में, आप्यूटर" or "आप्यूटर, फ़ोल्ड, किसने बचार")."""
    return sum(_garbled_hint(w) for w in re.split(r"[,।.?!\s]+", text or "") if w) >= 2


def prompt_echo(text: str, conf: float) -> bool:
    """With nothing clear to hear, Whisper repeats its own hint list ("ब्राउज़र, नोटप्यूटर, माउस")."""
    if garbled_hints(text):
        return True
    if conf >= 0.45:
        # A noisy room can also give a "sure" echo: only hint words (or pieces of them), said over and over
        # ("ब्राउज़र, वाई-फ़ाई, वाई-फ़ाई, ब्राउज़र, वाईटर, वाईटर"). A real answer has other words or no repeats.
        raw = [w for w in re.split(r"[,।.?!\s]+", (text or "").lower()) if w]
        starts = {w[:3] for w in re.split(r"[,।.\s]+", (HINDI_PROMPT + " " + ENGLISH_PROMPT).lower()) if w}
        return len(raw) >= 4 and len(set(raw)) <= 0.7 * len(raw) and sum(w[:3] in starts for w in raw) >= 0.8 * len(raw)
    hints = {skeleton(w) for w in re.split(r"[,।.\s]+", HINDI_PROMPT + " " + ENGLISH_PROMPT) if w}
    words = [skeleton(w) for w in re.split(r"[,।.?!\s]+", text or "") if skeleton(w)]
    return bool(words) and sum(w in hints or any(w[:3] == h[:3] for h in hints if len(h) >= 3) for w in words) >= 0.7 * len(words)


def whisper_garbage(text: str) -> bool:
    """Whisper on short or quiet audio can loop ("। । । ।") or repeat one word. Treat that as not heard."""
    t = (text or "").strip()
    letters = sum(ch.isalpha() for ch in t)
    if not t or letters < max(2, len(t) * 0.4):
        return True
    words = t.split()
    return len(words) >= 4 and max(words.count(w) for w in set(words)) >= len(words) * 0.5


def find_model(models_dir: Path, lang: str) -> Path | None:
    """Find Vosk model folder for `lang` ('en' or 'hi')."""
    stt_dir = models_dir / "stt"
    for base in (stt_dir, models_dir):
        if not base.is_dir():
            continue
        exact = base / f"vosk-{lang}"
        if exact.is_dir():
            return exact
        for d in sorted(base.iterdir()):
            n = d.name.lower()
            if n.startswith("."):  # Mac leftovers on a pendrive (._vosk-model-...)
                continue
            if d.is_dir() and n.startswith("vosk-model") and f"-{lang}" in n:
                return d
    return None


WHISPER_SIZES = ("tiny", "base", "small", "medium")  # smallest first


def _whisper_size(name: str) -> int:
    n = name.lower()
    return next((i for i, s in enumerate(WHISPER_SIZES) if s in n), len(WHISPER_SIZES))


def find_whisper_model(models_dir: Path, ram_gb: float | None = None, wanted: str = "") -> Path | None:
    """Find a local faster-whisper (CTranslate2) directory or whisper.cpp GGML .bin file.

    With several installed: `wanted` (config "whisper_model") wins; otherwise 8 GB laptops take the
    biggest up to "small" (best Hindi) and 4 GB laptops the smallest from "base" up (small is too slow
    there: measure with tools/pilot_check.py)."""
    stt_dir = models_dir / "stt"
    found: list[Path] = []
    for base in (stt_dir, models_dir):
        if not base.is_dir():
            continue
        found += [d for d in sorted(base.iterdir())
                  if d.is_dir() and not d.name.startswith(".") and "whisper" in d.name.lower() and (d / "model.bin").is_file()]
        found += [f for f in sorted(base.glob("ggml-*.bin")) if f.is_file()]
    if not found:
        return None
    if wanted:
        hit = [f for f in found if wanted.lower() in f.name.lower()]
        if hit:
            return hit[0]
    if ram_gb is None:
        return found[0]
    if ram_gb >= 7.5:
        ok = [f for f in found if _whisper_size(f.name) <= 2] or found
        return max(ok, key=lambda f: _whisper_size(f.name))
    ok = [f for f in found if _whisper_size(f.name) >= 1] or found
    return min(ok, key=lambda f: _whisper_size(f.name))


def _rms_energy(pcm_bytes: bytes) -> float:
    """Fast RMS energy (0..32768) for 16-bit mono PCM without numpy overhead."""
    n = len(pcm_bytes) // 2
    if n == 0:
        return 0.0
    samples = struct.unpack(f"<{n}h", pcm_bytes[: n * 2])
    sq = sum(s * s for s in samples)
    return math.sqrt(sq / n)


def _pcm_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm_bytes)
    return buf.getvalue()


def _friendly_mic_error(err: Exception) -> tuple[str, str]:
    """Turn raw PortAudio/OS mic exceptions into clear user-facing error codes and messages."""
    low = str(err or "").lower()
    if any(k in low for k in ("access", "denied", "permission", "not allowed", "privacy", "unanticipated host error")):
        return (
            "mic_permission",
            "Microphone access is blocked. Allow microphone in Windows Settings -> Privacy -> Microphone.",
        )
    if any(k in low for k in ("no default input", "device -1", "invalid device", "0 channels", "invalid number of channels", "no input")):
        return (
            "mic_missing",
            "No microphone found. Please check if your microphone is plugged in or enabled.",
        )
    return ("mic_error", str(err))


class STT:
    # Listening speed: seconds of work per second of speech. Above this (a 4 s answer heard in over 5 s) the
    # laptop is too slow for the model, and a smaller one is used if it is installed. Measured, not guessed.
    SLOW_RATIO = 1.3
    SPEED_SAMPLES = 4

    def __init__(self, models_dir: Path, bin_dir: Path | None = None, log: Callable[[str], None] = print,
                 ram_gb: float | None = None, whisper_model: str = "", speed_file: Path | None = None):
        self.models_dir = Path(models_dir)
        self.bin_dir = Path(bin_dir) if bin_dir else self.models_dir.parent / "bin"
        self.log = log
        self._models: dict[str, object] = {}
        self._paths = {lang: find_model(self.models_dir, lang) for lang in ("en", "hi")}
        self._whisper_path = find_whisper_model(self.models_dir, ram_gb, whisper_model)
        self._whisper_model = None
        self._said: list[tuple[float, str]] = []  # what Didi said lately (both windows), to tell her voice from the child's
        self._pinned = bool(whisper_model)  # the teacher chose a model in pragya.config.json: never switch it
        self._speed_file = Path(speed_file) if speed_file else None
        self._ratios: list[float] = []
        self._slow_hint = False
        self._load_speed_choice()
        self._whisper_cli = self._find_whisper_cli()
        self._has_faster_whisper = self._check_faster_whisper()
        from . import vad
        self._vad = vad.load(self.models_dir, self.log)
        self._has_silero = self._vad is not None

        self._audio_err = ""
        try:
            import sounddevice  # noqa: F401
            self._audio_ok = True
        except Exception as e:  # noqa: BLE001
            self.log(f"stt: sounddevice not available ({e})")
            self._audio_ok = False
            self._audio_err = f"sounddevice: {e}"

        self._vosk_err = ""
        try:
            import vosk
            vosk.SetLogLevel(-1)
            self._vosk_ok = True
        except Exception as e:  # noqa: BLE001
            self.log(f"stt: vosk not available ({e})")
            self._vosk_ok = False
            self._vosk_err = f"vosk: {e}"

        self._ok = self._audio_ok and (self._vosk_ok or self._whisper_available())
        self._jobs: queue.Queue = queue.Queue()
        self._cancel = threading.Event()
        self._wake_cfg: dict | None = None
        self._last_pcm: tuple[str, bytes] | None = None
        self._thread = threading.Thread(target=self._run, name="mic", daemon=True)
        self._thread.start()

    def _check_faster_whisper(self) -> bool:
        try:
            import faster_whisper  # noqa: F401
            return True
        except Exception as e:  # noqa: BLE001
            if self._whisper_path is not None and self._whisper_path.is_dir():  # the model is here but cannot run
                from .winfix import dll_hint

                self.log(f"stt: whisper not available ({e}).{dll_hint(e)}")
            return False

    def _find_whisper_cli(self) -> Path | None:
        for p in (
            self.bin_dir / "whisper" / "whisper-cli.exe",
            self.bin_dir / "whisper" / "whisper-cli",
            self.bin_dir / "whisper" / "main.exe",
            self.bin_dir / "whisper" / "main",
        ):
            if p.is_file():
                return p
        return None

    def _whisper_available(self) -> bool:
        if self._whisper_path is None:
            return False
        if self._whisper_path.is_dir() and self._has_faster_whisper:
            return True
        if self._whisper_path.is_file() and self._whisper_cli is not None:
            return True
        return False

    # ------------------------------------------------------------ public
    def capabilities(self) -> dict:
        vosk_langs = [l for l, p in self._paths.items() if p and self._vosk_ok]
        whisper_ok = self._whisper_available()
        langs = sorted(set(vosk_langs + (["en", "hi"] if whisper_ok else [])))
        avail = self._audio_ok and (bool(vosk_langs) or whisper_ok)
        reason = self._audio_err or self._vosk_err or ("" if avail else "no speech model in models/stt")
        return {
            "available": avail,
            "reason": reason,
            "langs": langs,
            "engines": {
                "whisper": whisper_ok,
                "whisper_model": self._whisper_path.name if whisper_ok and self._whisper_path else None,
                "vosk": bool(vosk_langs),
                "vad": "silero" if self._has_silero else "adaptive_rms",
            },
        }

    def model(self, lang: str):
        if lang not in self._models:
            path = self._paths.get(lang) or self._paths.get("en") or self._paths.get("hi")
            if not (self._vosk_ok and path):
                return None
            import vosk

            t0 = time.time()
            self._models[lang] = vosk.Model(str(path))
            self.log(f"stt: loaded {path.name} in {time.time() - t0:.1f}s")
        return self._models[lang]

    ECHO_SECONDS = 25.0  # after she stops talking, her words can still come back from the room

    def note_said(self, text: str) -> None:
        """A window started speaking: remember the words, with roughly when she will have finished."""
        t = " ".join(str(text or "").split())[:600]
        if t:
            now = time.monotonic()
            self._said = [(at, s) for at, s in self._said if now - at < 120][-5:] + [(now + len(t) / 12.0, t)]

    def is_echo(self, heard: str) -> bool:
        """The mic heard Didi herself (from the speakers), not the child."""
        import difflib

        def words(t: str) -> list[str]:
            return [k for k in (skeleton(w) for w in re.split(r"[\s,।.?!]+", t or "")) if len(k) >= 2]

        heard_w = words(heard)
        if len(heard_w) < 2:
            return False
        now = time.monotonic()
        for ends, said in self._said:
            if now - ends > self.ECHO_SECONDS:
                continue
            mine = set(words(said))
            same = sum(any(w == m or (len(w) >= 4 and difflib.SequenceMatcher(None, w, m).ratio() >= 0.75) for m in mine)
                       for w in heard_w)
            if same >= 3 and same >= 0.75 * len(heard_w):  # short replies ("नमस्ते दीदी") are the child's
                return True
        return False
        now = time.monotonic()
        for ends, said in self._said:
            if now - ends > self.ECHO_SECONDS:
                continue
            s = skeleton(said)
            match = difflib.SequenceMatcher(None, h, s, autojunk=False)
            same = sum(b.size for b in match.get_matching_blocks())
            if same >= 0.65 * len(h):
                return True
        return False

    def _whisper_choices(self) -> list[Path]:
        """Installed faster-whisper folders, smallest first."""
        out = []
        for base in (self.models_dir / "stt", self.models_dir):
            if base.is_dir():
                out += [d for d in base.iterdir() if d.is_dir() and not d.name.startswith(".")
                        and "whisper" in d.name.lower() and (d / "model.bin").is_file()]
        return sorted(out, key=lambda d: _whisper_size(d.name))

    def _load_speed_choice(self) -> None:
        """A laptop found too slow before keeps the smaller model from its first word (saved in the data folder)."""
        if self._pinned or not self._speed_file or not self._speed_file.is_file():
            return
        try:
            name = json.loads(self._speed_file.read_text(encoding="utf-8")).get("whisper", "")
        except (OSError, ValueError):
            return
        hit = next((d for d in self._whisper_choices() if d.name == name), None)
        if hit and self._whisper_path and _whisper_size(hit.name) < _whisper_size(self._whisper_path.name):
            self._whisper_path = hit
            self.log(f"stt: using {hit.name} (this laptop was too slow for a bigger model)")

    def _note_speed(self, work_s: float, speech_s: float) -> None:
        """After each hearing: if this laptop keeps taking much longer than the child spoke, step down a size."""
        if speech_s < 1.0 or self._pinned or not self._whisper_path:
            return
        self._ratios = (self._ratios + [work_s / speech_s])[-self.SPEED_SAMPLES:]
        if len(self._ratios) < self.SPEED_SAMPLES or sorted(self._ratios)[len(self._ratios) // 2] <= self.SLOW_RATIO:
            return
        now = _whisper_size(self._whisper_path.name)
        smaller = [d for d in self._whisper_choices() if 1 <= _whisper_size(d.name) < now]  # "tiny" is too weak for Hindi
        ratio = sorted(self._ratios)[len(self._ratios) // 2]
        self._ratios = []
        if not smaller:
            if not self._slow_hint:
                self._slow_hint = True
                self.log(f"stt: listening is slow on this laptop ({ratio:.1f} s per second of speech): "
                         f"add models/stt/whisper-base to make it faster")
            return
        new = smaller[-1]  # the biggest of the smaller ones
        self.log(f"stt: {self._whisper_path.name} too slow here ({ratio:.1f} s per second of speech): switching to {new.name}")
        self._whisper_path, self._whisper_model = new, None
        if self._speed_file:
            try:
                self._speed_file.write_text(json.dumps({"whisper": new.name}), encoding="utf-8")
            except OSError:
                pass

    def _get_whisper(self):
        if self._whisper_model is None and self._whisper_path and self._whisper_path.is_dir() and self._has_faster_whisper:
            from faster_whisper import WhisperModel
            import os

            t0 = time.time()
            # Listening and the AI take turns (she listens, then answers), so listening may use most cores:
            # half the cores made a 4-thread school laptop take twice as long to hear a child.
            threads = max(2, min(8, (os.cpu_count() or 2) - 1))
            self._whisper_model = WhisperModel(
                str(self._whisper_path),
                device="cpu",
                compute_type="int8",
                cpu_threads=threads,
            )
            self.log(f"stt: loaded whisper {self._whisper_path.name} (int8) in {time.time() - t0:.1f}s")
        return self._whisper_model

    def warm_up(self, langs=("hi", "en")) -> None:
        for l in langs:
            try:
                self.model(l)
            except Exception as e:  # noqa: BLE001
                self.log(f"stt: warm-up {l} failed: {e}")
        if self._whisper_available():
            try:
                model = self._get_whisper()
                if model is not None:  # the first real hearing is slow (memory set-up): do it now, not on a child
                    import numpy as np

                    t0 = time.time()
                    noise = (np.random.default_rng(0).standard_normal(SAMPLE_RATE) * 0.01).astype(np.float32)
                    list(model.transcribe(noise, language="hi", beam_size=1, vad_filter=False, max_new_tokens=2)[0])
                    self.log(f"stt: whisper warmed up in {time.time() - t0:.1f}s")
            except Exception as e:  # noqa: BLE001
                self.log(f"stt: whisper warm-up failed: {e}")

    def listen(
        self,
        lang: str,
        phrases: list[str] | None = None,
        max_seconds: float = 8.0,
        on_partial: Callable[[str], None] | None = None,
        mode: str = "auto",
        commands: list[str] | None = None,
        hints: list[str] | None = None,
    ) -> dict:
        """Blocking. Returns {'ok', 'text', 'conf', 'seconds', 'words', 'engine'}.
        mode:
          - 'read_aloud': forces Vosk for literal word-level confidence (B1)
          - 'agent' | 'b2' | 'free': prefers Whisper when available, falls back to Vosk
          - 'auto': uses Vosk if `phrases` is given, else prefers Whisper for free speech
        """
        if not self.capabilities()["available"]:
            return {"ok": False, "error": "speech recognition not installed", "text": ""}
        fut: Future = Future()
        self._cancel.clear()
        self._jobs.put((
            "listen",
            dict(lang=lang, phrases=phrases, max_seconds=max_seconds, on_partial=on_partial, mode=mode,
                 commands=commands, hints=hints),
            fut,
        ))
        try:
            r = fut.result(timeout=max_seconds + 15)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e), "text": ""}
        text = r.get("text") or ""
        if text and r.get("engine") == "whisper":
            text = cut_loop(text)
            if prompt_echo(text, float(r.get("conf") or 0)):
                self.log(f"stt: ignored hint words heard in noise: {text!r}")
                text = ""
            r = dict(r, text=text)
        if text and self.is_echo(text):
            self.log(f"stt: ignored Didi's own voice: {text!r}")
            r = dict(r, text="", echo=True)
        return r

    def transcribe_pcm(self, pcm_bytes: bytes, lang: str = "en", mode: str = "free") -> dict:
        """Transcribe raw 16 kHz mono int16 PCM bytes offline (useful for testing & pipelines)."""
        if self._whisper_available() and mode != "read_aloud":
            res = self._transcribe_whisper(pcm_bytes, lang, mode)
            if res.get("ok"):
                return res
        return self._transcribe_vosk_pcm(pcm_bytes, lang)

    def cancel(self) -> None:
        self._cancel.set()

    def set_wake(
        self,
        enabled: bool,
        lang: str = "hi",
        words: list[str] | None = None,
        on_wake: Callable[[], None] | None = None,
    ) -> None:
        self._wake_cfg = (
            {"lang": lang, "words": words or ["एआई दीदी", "ai didi", "कंप्यूटर दीदी", "computer didi", "प्रगति दीदी", "pragati didi"], "cb": on_wake}
            if enabled
            else None
        )
        self._jobs.put(("wake", None, None))

    # ------------------------------------------------------------ mic thread
    def _recognizer(self, lang: str, phrases: list[str] | None):
        import vosk

        model = self.model(lang)
        if model is None:
            return None
        if phrases:
            grammar = json.dumps(sorted({p.lower() for p in phrases}) + ["[unk]"], ensure_ascii=False)
            rec = vosk.KaldiRecognizer(model, SAMPLE_RATE, grammar)
        else:
            rec = vosk.KaldiRecognizer(model, SAMPLE_RATE)
        rec.SetWords(True)
        return rec

    def _run(self) -> None:
        while True:
            try:
                kind, args, fut = self._jobs.get(timeout=0.3)
            except queue.Empty:
                if self._wake_cfg:
                    self._do_wake()
                continue
            if kind == "listen":
                try:
                    fut.set_result(self._do_listen(**args))
                except Exception as e:  # noqa: BLE001
                    code, msg = _friendly_mic_error(e)
                    self.log(f"stt: mic error ({code}): {e}")
                    fut.set_result({"ok": False, "error": msg, "error_code": code, "text": ""})

    def _stream(self):
        import sounddevice as sd

        return sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=BLOCK_FRAMES, dtype="int16", channels=1)

    def _should_use_whisper(self, phrases: list[str] | None, mode: str) -> bool:
        if phrases or mode == "read_aloud":
            return False
        return self._whisper_available()

    def hear_commands(self, pcm: bytes, lang: str, commands: list[str]) -> dict | None:
        """Is this recording one of our commands? Vosk may only choose between the command phrases
        (or "[unk]"), so "शुरू करो" cannot turn into "शुर ब्रों". Returns the result, or None if unsure."""
        if not (self._vosk_ok and commands):
            return None
        model = self.model(lang)
        if model is None:
            return None
        cache = self.__dict__.setdefault("_cmd_cache", {})
        key = (lang, hash(tuple(commands)))
        if key not in cache:  # only phrases whose every word the model knows
            cache[key] = sorted({c for c in commands if c.split() and all(model.vosk_model_find_word(w) >= 0 for w in c.split())})
        keep = cache[key]
        if not keep:
            return None
        import vosk

        rec = vosk.KaldiRecognizer(model, SAMPLE_RATE, json.dumps(keep + ["[unk]"], ensure_ascii=False))
        rec.SetWords(True)
        rec.AcceptWaveform(pcm + b"\0" * 8000)
        raw = json.loads(rec.FinalResult())
        if "[unk]" in (raw.get("text") or ""):
            return None
        out = self._pack(raw)
        if out["text"] in keep and out["conf"] >= 0.6:
            out["engine"] = "vosk-commands"
            return out
        return None

    def _do_listen(self, lang, phrases, max_seconds, on_partial, mode="auto", commands=None, hints=None) -> dict:
        use_whisper = self._should_use_whisper(phrases, mode)
        rec = self._recognizer(lang, phrases) if (not use_whisper or self._vosk_ok) else None
        if not use_whisper and rec is None:
            return {"ok": False, "error": "no model", "text": ""}

        heard_speech = False
        last_partial = ""
        t0 = time.time()
        last_voice_t = t0
        noise_floor = 250.0
        pcm = bytearray()
        self._last_pcm = None
        if self._vad:
            self._vad.reset()

        with self._stream() as stream:
            while time.time() - t0 < max_seconds and not self._cancel.is_set():
                data, _ = stream.read(BLOCK_FRAMES)
                chunk = bytes(data)
                pcm += chunk

                rms = _rms_energy(chunk)
                if not heard_speech:
                    noise_floor = 0.85 * noise_floor + 0.15 * min(rms, 400.0)
                speech_thresh = max(120.0, noise_floor * 1.8)

                # Silero knows speech from noise; loudness is only the fallback when its model is missing.
                voiced = self._vad.is_speech(chunk) if self._vad else rms > speech_thresh
                if voiced:
                    heard_speech = True
                    last_voice_t = time.time()

                # Live partial feedback via Vosk even when final pass uses Whisper
                if rec is not None:
                    if rec.AcceptWaveform(chunk):
                        res = json.loads(rec.Result())
                        if res.get("text", "").strip() and res["text"] != "[unk]":
                            if not use_whisper:
                                if not phrases:
                                    self._last_pcm = (lang, bytes(pcm))
                                out = self._pack(res)
                                out["engine"] = "vosk"
                                return out
                    else:
                        partial = json.loads(rec.PartialResult()).get("partial", "")
                        if partial and partial != last_partial:
                            last_partial = partial
                            if not self._vad:  # Vosk also "hears" words in noise; trust Silero when we have it
                                heard_speech, last_voice_t = True, time.time()
                            if on_partial:
                                try:
                                    on_partial(partial)
                                except Exception:  # noqa: BLE001
                                    pass

                # VAD end-of-speech: 850ms silence after speech started
                now = time.time()
                if heard_speech and (now - last_voice_t) > 0.85 and (now - t0) > 1.0:
                    break
                # Give up early if nobody spoke in the first 5 seconds
                if not heard_speech and (now - t0) > 5.0:
                    break

        pcm_bytes = bytes(pcm)
        if not phrases and heard_speech:
            self._last_pcm = (lang, pcm_bytes)

        # 1. A short command? Matching against the command list is far more reliable than free listening
        #    (tested 9 Dec: 18/20 spoken commands right, Whisper-small 9/20).
        if commands and heard_speech and mode not in ("read_aloud", "read", "b2", "b3"):
            cmd = self.hear_commands(pcm_bytes, lang, commands)
            if cmd:
                return cmd

        if use_whisper and heard_speech:
            w_res = self._transcribe_whisper(pcm_bytes, lang, mode, hints)
            if w_res.get("ok") and w_res.get("text"):
                return w_res

        if rec is not None:
            out = self._pack(json.loads(rec.FinalResult()))
            out["engine"] = "vosk"
            return out
        return {"ok": True, "text": "", "conf": 0.0, "seconds": 0.0, "words": [], "engine": "none"}

    @property
    def vocab(self):
        if getattr(self, "_vocab", None) is None:
            from . import paths
            from .vocab import Vocab
            self._vocab = Vocab(paths.CONTENT_DIR)
        return self._vocab

    def _transcribe_whisper(self, pcm_bytes: bytes, lang: str, mode: str, hints: list[str] | None = None) -> dict:
        t0 = time.time()
        # The language is the one the child chose: guessing it turned Hindi into "hai negara jola ka tv".
        w_lang = "hi" if lang == "hi" else "en"
        prompt = DISFLUENCY_PROMPT if mode in ("b2", "b3") else (HINDI_PROMPT if w_lang == "hi" else ENGLISH_PROMPT)
        if mode == "read":  # a child reading a sentence aloud: English only, the sentence as spelling hints
            # Only the spelling of the longer words, as a list: the whole sentence as a prompt made Whisper
            # "hear" it even in a mumble, which would pass a child who did not read it.
            seen = []
            for w in re.findall(r"[A-Za-z']+", " ".join(hints or [])):
                if len(w) > 3 and w.lower() not in (x.lower() for x in seen):
                    seen.append(w)
            w_lang, prompt = "en", "Hello. " + (", ".join(seen[:12]) + "." if seen else "")
        elif hints and mode not in ("b2", "b3"):
            # The answers this screen expects, as a plain word list: Whisper then spells them our way.
            prompt = prompt + " " + ", ".join(h for h in hints[:20] if h) + "."

        model = self._get_whisper()
        if model is not None:
            try:
                import numpy as np

                audio = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                secs = len(pcm_bytes) / (SAMPLE_RATE * 2)
                # Whisper sometimes repeats one word until it runs out ("ब्राउडर, ब्राउडर, ..." took 11 s).
                # A child says at most ~3 words a second; Hindi script needs ~4 tokens a word.
                max_tokens = int(min(220, 24 + secs * 14))

                def _run_one(try_lang: str, try_prompt: str, beam: int | None = None) -> tuple[str, float, list[dict], str]:
                    segments, info = model.transcribe(
                        audio,
                        language=try_lang,
                        initial_prompt=try_prompt,
                        temperature=0.0,
                        # Short answers ("हाँ", "माउस") are where it went wrong; a wider search costs little there.
                        beam_size=beam or (5 if secs < 3.0 else 2),
                        condition_on_previous_text=False,
                        vad_filter=True,
                        word_timestamps=True,
                        max_new_tokens=max_tokens,
                        repetition_penalty=1.1,
                    )
                    segs = list(segments)
                    txt = " ".join(s.text.strip() for s in segs if s.text).strip()
                    wds = []
                    for s in segs:
                        for w in getattr(s, "words", None) or []:
                            wds.append({"w": w.word.strip(), "c": round(float(getattr(w, "probability", 0.9)), 2)})
                    cf = round(sum(w["c"] for w in wds) / len(wds), 2) if wds else 0.85
                    return txt, cf, wds, getattr(info, "language", try_lang)

                def _score(txt: str, cf: float) -> tuple[str, float]:
                    """Our spelling of the tech words, and how much to trust this reading."""
                    if not txt or whisper_garbage(txt):
                        return txt, -1.0
                    fixed, known = self.vocab.fix(txt) if mode in FREE_MODES else (txt, 0)
                    return fixed, cf + (0.12 if known else 0.0)

                text, conf, words, det_lang = _run_one(w_lang, prompt)
                text, score = _score(text, conf)
                # Children mix Hindi and English whatever language they chose: Hinglish forced into English
                # came out as "My bike got hit" for "wifi kya hai", English forced into Hindi as noise.
                # If the first reading is weak, read it in the other language too and keep the better one.
                if mode in FREE_MODES + ("b2", "b3") and score < 0.75:
                    other = "en" if w_lang == "hi" else "hi"
                    if mode in FREE_MODES or other == "en":  # spoken-English lessons stay in English
                        # A quick second look (beam 1): it only has to beat a weak first reading.
                        o_text, o_conf, o_words, o_det = _run_one(other, HINDI_PROMPT if other == "hi" else ENGLISH_PROMPT, beam=1)
                        o_text, o_score = _score(o_text, o_conf)
                        if o_score > score + 0.05:
                            text, conf, words, det_lang, score = o_text, o_conf, o_words, o_det, o_score

                secs = round(secs, 2)
                self.log(f"stt: whisper ({time.time() - t0:.2f}s, {det_lang}, conf={conf}, score={score:.2f}) -> {text!r}")
                self._note_speed(time.time() - t0, secs)
                if whisper_garbage(text):
                    return {"ok": True, "text": "", "conf": 0.0, "seconds": 0.0, "words": [], "engine": "whisper"}
                return {
                    "ok": True,
                    "text": text,
                    "conf": conf,
                    "seconds": secs,
                    "words": words,
                    "engine": "whisper",
                    "detected_lang": det_lang,
                }
            except Exception as e:  # noqa: BLE001
                self.log(f"stt: faster-whisper failed ({e})")

        if self._whisper_cli and self._whisper_path and self._whisper_path.is_file():
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    wav_path = Path(tmp) / "in.wav"
                    wav_path.write_bytes(_pcm_to_wav_bytes(pcm_bytes))
                    cmd = [
                        str(self._whisper_cli),
                        "-m", str(self._whisper_path),
                        "-f", str(wav_path),
                        "-l", w_lang or "auto",
                        "--no-timestamps",
                        "-nt",
                    ]
                    out = subprocess.run(cmd, check=True, timeout=15, capture_output=True, text=True)
                    text = " ".join(out.stdout.split()).strip()
                    secs = round(len(pcm_bytes) / (SAMPLE_RATE * 2), 2)
                    return {"ok": True, "text": text, "conf": 0.85, "seconds": secs, "words": [], "engine": "whisper.cpp"}
            except Exception as e:  # noqa: BLE001
                self.log(f"stt: whisper.cpp failed ({e})")

        return {"ok": False, "text": ""}

    def _transcribe_vosk_pcm(self, pcm_bytes: bytes, lang: str) -> dict:
        rec = self._recognizer(lang, None)
        if rec is None:
            return {"ok": False, "error": "no model", "text": ""}
        rec.AcceptWaveform(pcm_bytes + b"\0" * 8000)
        out = self._pack(json.loads(rec.FinalResult()))
        out["engine"] = "vosk"
        return out

    def rehear(self, words: list[str]) -> dict | None:
        """Hear the last free question again, allowing only `words`. None if there is nothing to hear."""
        if not self._last_pcm or not words or not self._vosk_ok:
            return None
        lang, pcm = self._last_pcm
        rec = self._recognizer(lang, words)
        if rec is None:
            return None
        rec.AcceptWaveform(pcm + b"\0" * 8000)
        out = self._pack(json.loads(rec.FinalResult()))
        out["engine"] = "vosk"
        return out

    @staticmethod
    def _pack(res: dict) -> dict:
        text = (res.get("text") or "").replace("[unk]", "").strip()
        words = res.get("result") or []
        conf = sum(w.get("conf", 0) for w in words) / len(words) if words else 0.0
        secs = round(words[-1].get("end", 0) - words[0].get("start", 0), 2) if words else 0.0
        return {
            "ok": True,
            "text": text,
            "conf": round(conf, 2),
            "seconds": secs,
            "words": [{"w": w.get("word"), "c": round(w.get("conf", 0), 2)} for w in words],
        }

    WAKE_MIN_CONF = 0.65

    def _wake_confirmed(self, res: dict, cfg: dict, recent: list[tuple[bytes, bool]]) -> bool:
        """Two checks, like phone assistants: a cheap first pass (the name-only word list), then a stricter
        second look, so 30 children talking do not wake her by mistake. Every rejection is logged."""
        text = (res.get("text") or "").lower()
        if not any(w.lower() in text for w in cfg["words"]):
            return False
        words = [w for w in res.get("result", []) if w.get("word", "") != "[unk]"]
        conf = min((w.get("conf", 0.0) for w in words), default=0.0)
        if conf < self.WAKE_MIN_CONF:
            self.log(f"stt: wake rejected (unsure {conf:.2f}): {text}")
            return False
        if self._vad and sum(v for _, v in recent[-6:]) == 0:
            self.log(f"stt: wake rejected (no speech, only noise): {text}")
            return False
        # Second pass: listen to the same audio with the full vocabulary. If it hears other words there
        # instead of the name ("प्रगति" inside a sentence about something else is fine), it was a false wake.
        model = self.model(cfg["lang"])
        names = [w for w in cfg["words"] if " " not in w]
        if model is not None and any(model.vosk_model_find_word(w.lower()) >= 0 for w in names):
            import vosk

            free = vosk.KaldiRecognizer(model, SAMPLE_RATE)
            free.AcceptWaveform(b"".join(c for c, _ in recent))
            heard = json.loads(free.FinalResult()).get("text", "").lower()
            if not any(w.lower() in heard for w in names):
                self.log(f"stt: wake rejected (second check heard: {heard!r})")
                return False
        return True

    def _do_wake(self) -> None:
        cfg = self._wake_cfg
        if not cfg or not self._vosk_ok:
            time.sleep(0.3)
            return
        rec = self._recognizer(cfg["lang"], cfg["words"])
        if rec is None:
            return
        recent: list[tuple[bytes, bool]] = []  # last ~2.5 s: (audio, was it speech)
        if self._vad:
            self._vad.reset()
        try:
            with self._stream() as stream:
                while self._wake_cfg is cfg and self._jobs.empty():
                    data, _ = stream.read(BLOCK_FRAMES)
                    chunk = bytes(data)
                    voiced = self._vad.is_speech(chunk) if self._vad else True
                    recent = (recent + [(chunk, voiced)])[-10:]
                    if rec.AcceptWaveform(chunk):
                        res = json.loads(rec.Result())
                        if self._wake_confirmed(res, cfg, recent):
                            self.log("stt: wake word")
                            if cfg["cb"]:
                                cfg["cb"]()
                            return
        except Exception as e:  # noqa: BLE001
            self.log(f"stt: wake loop stopped: {e}")
            time.sleep(1)
