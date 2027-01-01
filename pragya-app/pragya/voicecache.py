"""Sentences Didi has already said, kept as sound on this laptop, so she says them again at once.

Making a sentence takes the voice engine one to six seconds; reading it from the disk takes a few milliseconds.
Her greeting, the lessons and her praise are said again and again, also after a restart. The page (ui/js/voice.js)
asks for a sentence by a SHA-256 key of the voice, the language and the words. Oldest unused are dropped first."""
from __future__ import annotations

import os
import re
import threading
from pathlib import Path

KEY = re.compile(r"[0-9a-f]{64}")
MAX_SOUND = 4 * 1024 * 1024  # one sentence is about 0.2 MB; 4 MB is a minute and a half


class VoiceCache:
    def __init__(self, folder: Path | str, max_bytes: int = 120 * 1024 * 1024):  # about 45 minutes of speech
        self.folder = Path(folder)
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._size: int | None = None

    def _file(self, key: str) -> Path | None:
        return self.folder / f"{key}.wav" if KEY.fullmatch(key or "") else None

    def get(self, key: str) -> bytes | None:
        f = self._file(key)
        if f is None:
            return None
        try:
            data = f.read_bytes()
            os.utime(f)  # used now: dropped last
        except OSError:
            return None
        return data if data[:4] == b"RIFF" else None

    def put(self, key: str, data: bytes) -> bool:
        f = self._file(key)
        if f is None or data[:4] != b"RIFF" or len(data) > MAX_SOUND:
            return False
        with self._lock:
            try:
                self.folder.mkdir(parents=True, exist_ok=True)
                tmp = f.with_suffix(".tmp")
                tmp.write_bytes(data)
                os.replace(tmp, f)  # a laptop switched off half way never leaves half a sentence
                if self._size is None:
                    self._size = sum(p.stat().st_size for p in self.folder.glob("*.wav"))
                else:
                    self._size += len(data)
                if self._size > self.max_bytes:
                    self._prune()
            except OSError:  # a full disk: she simply makes the sentence again next time
                return False
        return True

    def _prune(self) -> None:
        files = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in self.folder.glob("*.wav")), key=lambda x: x[0])
        size = sum(s for _, s, _ in files)
        for _, s, p in files:
            if size <= self.max_bytes * 0.8:
                break
            try:
                p.unlink()
                size -= s
            except OSError:
                pass
        self._size = size
