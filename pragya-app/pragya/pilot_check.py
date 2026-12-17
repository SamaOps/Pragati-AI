"""
Pilot check: run once on a real school laptop before the pilot. Tells you if this laptop is ready.

    Pragati.exe --pilot-check            (installed app: the report opens in Notepad)
    python -m pragya --pilot-check       (from the source folder)
    add --quick to skip the AI model test (it takes about a minute)

Checks the laptop (RAM, disk, Windows, WebView2), that every model is installed, the microphone
(speak when asked), and how long listening, the voice and the AI take on THIS laptop's CPU.
Writes pilot_check.txt in the data folder: send it to the team.
"""
from __future__ import annotations

import os
import platform
import shutil
import sys
import time
import wave
from pathlib import Path

from . import paths

# How long a child will wait. Measured on the laptop, not guessed.
WHISPER_OK_S, WHISPER_SLOW_S = 2.5, 5.0
VOICE_OK_S = 2.0
AI_OK_S, AI_SLOW_S = 8.0, 15.0


class Report:
    def __init__(self):
        self.lines: list[str] = []
        self.fails = self.warns = 0

    def add(self, ok, name, detail=""):
        tag = {True: "PASS", False: "FAIL", None: "WARN"}[ok]
        self.fails += ok is False
        self.warns += ok is None
        line = f"[{tag}] {name}{': ' + str(detail) if detail else ''}"
        self.lines.append(line)
        print(line, flush=True)

    def note(self, text):
        self.lines.append(text)
        print(text, flush=True)


def _ask(text: str) -> None:
    """Tell the person at the laptop what to do (a message box in the installed app, else the console)."""
    if os.name == "nt" and getattr(sys, "frozen", False):
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "Pragati pilot check", 0x40)
    else:
        input(text + "  [press Enter]")


def _webview2() -> str | None:
    import winreg

    key = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for root, sub in ((winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\" + key),
                      (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\" + key), (winreg.HKEY_CURRENT_USER, "Software\\" + key)):
        try:
            with winreg.OpenKey(root, sub) as k:
                v = winreg.QueryValueEx(k, "pv")[0]
                if v and v != "0.0.0.0":
                    return v
        except OSError:
            pass
    return None


def _sample_clip() -> bytes | None:
    """A recorded Hindi sentence shipped with the app, at 16 kHz, so speed tests are the same everywhere."""
    import numpy as np

    for p in sorted((paths.UI_DIR / "voice-lab").glob("*-hi*.wav")):
        with wave.open(str(p)) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            sr = w.getframerate()
        return a[(np.arange(int(len(a) * 16000 / sr)) * sr / 16000).astype(int)].tobytes()
    return None


def run(quick: bool = False) -> Report:
    from .llm import Helper, choose_model, detect_hardware_tier
    from .safety import Safety
    from .stt import STT
    from .tts import TTS, load_config, load_voice

    r = Report()
    cfg = load_config(paths.install_dir() / "pragya.config.json")
    hw = detect_hardware_tier()
    r.note(f"Pragati pilot check  {time.strftime('%Y-%m-%d %H:%M')}  {platform.platform()}  {platform.processor()}")
    r.note(f"Install: {paths.install_dir()}   Data: {paths.data_dir()}")

    # 1. The laptop
    r.add(True if hw["ram_gb"] >= 7.5 else None if hw["ram_gb"] >= 3.5 else False, "RAM",
          f"{hw['ram_gb']} GB ({'AI tutor on' if hw['ram_gb'] >= 7.5 else 'written answers only, no AI tutor'})")
    r.add(True if (os.cpu_count() or 1) >= 4 else None, "CPU cores", os.cpu_count())
    free = shutil.disk_usage(paths.data_dir()).free / 1e9
    r.add(True if free >= 5 else None if free >= 2 else False, "Free disk", f"{free:.1f} GB")
    sync_ok = bool(str(cfg.get("sync_url") or "").strip() and str(cfg.get("sync_token") or "").strip())
    r.add(sync_ok, "Sends data to the dashboard",
          "sync settings found" if sync_ok else "pragya.config.json missing or has no sync_url/sync_token: this laptop will "
          "never appear on the dashboard. Run ComputerDidiSetup.exe again with pragya.config.json next to it")
    if os.name == "nt":
        v = _webview2()
        major = int(v.split(".")[0]) if v and v.split(".")[0].isdigit() else 0
        r.add(True if major >= 100 else None if v else False, "Edge WebView2 (window and voice)",
              (v or "missing: install MicrosoftEdgeWebView2RuntimeInstallerX64.exe")
              + ("" if not v or major >= 100 else "  OLD: her voice may not start. Install the offline WebView2 from the pendrive"))
    from . import winfix
    sac = winfix.smart_app_control()
    if sac:
        r.add(True if sac == "off" else None, "Smart App Control", sac + (
            "" if sac == "off" else ": Windows may block parts of Pragati (voice, listening) until the app is code-signed."
            " If anything is blocked: Windows Security > App & browser control > Smart App Control"))
    r.add(winfix.can_write(paths.documents_dir() / "Pragati") or None, "Saving children's work (Documents)",
          "ok" if winfix.can_write(paths.documents_dir() / "Pragati") else
          "blocked: allow Pragati in Windows Security > Ransomware protection > Controlled folder access")

    # 2. Models
    from . import winfix
    problems = winfix.check_models(paths.MODELS_DIR)
    if (paths.MODELS_DIR / winfix.MANIFEST).is_file():
        r.add(not problems, "Models copied completely", "; ".join(problems) or "every file is there, full size")
    else:
        r.add(None, "Models copied completely", "no models/manifest.json to check against (run tools/models_manifest.py)")
    swara = paths.UI_DIR / "swara-voice" / "voice-files" / "models"
    voices = winfix.visible(swara.glob("*.onnx")) if swara.is_dir() else []
    r.add(len(voices) >= 2, "Didi's voice files (Swara)", ", ".join(v.name for v in voices) or f"missing in {swara}")
    stt = STT(paths.MODELS_DIR, paths.BIN_DIR, log=lambda m: None, ram_gb=hw["ram_gb"],
              whisper_model=str(cfg.get("whisper_model", "")))
    caps = stt.capabilities()
    for lang in ("hi", "en"):
        r.add(bool(stt._paths.get(lang)), f"Vosk {lang} (commands)", stt._paths.get(lang).name if stt._paths.get(lang) else "missing")
    r.add(True if caps["engines"]["whisper"] else None, "Whisper (free speech)", caps["engines"]["whisper_model"] or "missing")
    r.add(caps["engines"]["vad"] == "silero" or None, "Silero (speech vs noise)",
          "ok" if caps["engines"]["vad"] == "silero" else "missing: noisy rooms will confuse her")
    tts = TTS(paths.MODELS_DIR, paths.BIN_DIR, cfg, log=lambda m: None, voice=load_voice(paths.CONTENT_DIR))
    r.add(bool(tts.engine_for("hi")), "Voice (Hindi)", tts.engine_for("hi") or "missing")
    model = choose_model(paths.MODELS_DIR / "llm", hw["ram_gb"], str(cfg.get("llm_model", "")))
    r.add(True if model else None, "AI model", model.name if model else
          "none that fits this laptop's memory: offline it answers from the answer bank"
          + ("" if hw["ram_gb"] >= 7.5 else ". For offline AI on 4 GB laptops add qwen2.5-1.5b-instruct-q4_k_m.gguf to models/llm"))
    engine = next((x for x in (paths.BIN_DIR / "llama" / "llama-server.exe", paths.BIN_DIR / "llama" / "llama-server") if x.is_file()), None)
    if model:
        r.add(True if engine else False, "AI engine (llama-server)", engine.name if engine else
              "missing: the AI model cannot run offline. Rebuild with tools\\build_windows.ps1 (it adds bin\\llama)")

    # 3. Speed on this CPU
    clip = _sample_clip()
    if clip and caps["engines"]["whisper"]:
        stt._transcribe_whisper(clip[:16000], "hi", "free")  # first run loads the model
        t = time.time()
        res = stt._transcribe_whisper(clip, "hi", "free")
        s = time.time() - t
        r.add(True if s <= WHISPER_OK_S else None if s <= WHISPER_SLOW_S else False, "Listening speed (Whisper)",
              f"{s:.1f} s for {len(clip) / 32000:.1f} s of speech -> {res.get('text', '')[:40]!r}"
              + ("" if s <= WHISPER_SLOW_S else "  TOO SLOW: add models/stt/whisper-base (4 GB laptops pick it)"))
    if tts.engine_for("hi"):
        t = time.time()
        ok = tts.synth("नमस्ते, मैं प्रगति दीदी हूँ। चलो सीखते हैं।", "hi").get("ok")
        s = time.time() - t
        r.add(bool(ok) and (True if s <= VOICE_OK_S else None), "Voice speed", f"{s:.1f} s for one sentence")

    # 4. Microphone
    if caps["available"]:
        _ask("Microphone test: after you press OK, say loudly:  \"प्रगति दीदी, शुरू करो\"")
        try:
            import sounddevice as sd

            rec = sd.rec(int(4 * 16000), samplerate=16000, channels=1, dtype="int16")
            sd.wait()
            pcm = rec.tobytes()
            peak = int(abs(rec).max())
            speech = stt._vad.is_speech(pcm) if stt._vad else peak > 2000
            r.add(True if speech and peak > 1500 else None if peak > 300 else False, "Microphone",
                  f"loudest {peak}/32767, speech {'heard' if speech else 'NOT heard'}"
                  + ("" if peak > 300 else ": check the mic is not muted (Settings > Privacy > Microphone)"))
            if speech:
                heard = stt.hear_commands(pcm, "hi", ["शुरू करो", "प्रगति दीदी", "आगे"])
                r.add(bool(heard) or None, "Command heard", heard.get("text") if heard else "not recognised (try a headset)")
        except Exception as e:  # noqa: BLE001
            r.add(False, "Microphone", e)
    else:
        r.add(False, "Microphone", caps.get("reason"))

    # 5. AI tutor
    if model and not quick:
        h = Helper(paths.CONTENT_DIR, paths.MODELS_DIR, paths.BIN_DIR, Safety(paths.CONTENT_DIR), log=lambda m: None)
        h.model = model
        t = time.time()
        h.start()
        while not h.ready and time.time() - t < 180:
            time.sleep(0.5)
        load_s = time.time() - t
        if h.ready:
            t = time.time()
            out = h._chat("फ़ोल्डर क्या होता है? एक वाक्य में बताओ।", "folders", "Hindi", max_tokens=60)
            s = time.time() - t
            r.add(True if s <= AI_OK_S else None if s <= AI_SLOW_S else False, "AI answer speed",
                  f"load {load_s:.0f} s, answer {s:.1f} s -> {str(out)[:50]!r}")
        else:
            r.add(False, "AI model", f"did not start in {load_s:.0f} s")
        h.stop()

    r.note(f"\nResult: {r.fails} FAIL, {r.warns} WARN. "
           + ("Ready for the pilot." if not r.fails else "Fix the FAIL lines before the pilot."))
    return r


def main(argv: list[str]) -> None:
    r = run(quick="--quick" in argv)
    out = paths.data_dir() / "pilot_check.txt"
    out.write_text("\n".join(r.lines) + "\n", encoding="utf-8")
    print(f"Saved: {out}")
    if os.name == "nt" and getattr(sys, "frozen", False):
        os.startfile(str(out))  # noqa: S606 - opens the report in Notepad
