"""
Silero VAD (v5, ONNX, ~2 MB, MIT): tells real speech from classroom noise, fans and tapping.

Loudness alone cannot do this: a noisy room is loud. Silero scores each 32 ms of audio 0..1.
Used for end-of-speech in listen() and as a second check on the wake word.
Needs onnxruntime (already installed for the Kokoro voice) and models/stt/silero_vad.onnx.
"""
from __future__ import annotations

from pathlib import Path

WINDOW = 512   # samples at 16 kHz = 32 ms (what Silero v5 expects)
CONTEXT = 64   # Silero v5 also looks at the last 64 samples of the previous window


class SileroVAD:
    def __init__(self, path: Path, threshold: float = 0.5):
        import numpy as np
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        self._np = np
        self._s = ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
        self.threshold = threshold
        self.reset()

    def reset(self) -> None:
        np = self._np
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._ctx = np.zeros((1, CONTEXT), dtype=np.float32)
        self._left = np.zeros(0, dtype=np.float32)

    def probs(self, pcm16: bytes) -> list[float]:
        """Speech probability for every full 32 ms window in this chunk (leftover samples carry over)."""
        np = self._np
        x = np.concatenate([self._left, np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0])
        out = []
        n = len(x) // WINDOW
        for i in range(n):
            w = x[i * WINDOW:(i + 1) * WINDOW].reshape(1, WINDOW)
            inp = np.concatenate([self._ctx, w], axis=1)
            p, self._state = self._s.run(None, {"input": inp, "state": self._state, "sr": np.array(16000, dtype=np.int64)})
            self._ctx = w[:, -CONTEXT:]
            out.append(float(p[0][0]))
        self._left = x[n * WINDOW:]
        return out

    def is_speech(self, pcm16: bytes, threshold: float | None = None) -> bool:
        """True if at least two windows in the chunk (~64 ms) look like speech: one alone is often a click."""
        th = self.threshold if threshold is None else threshold
        return sum(p >= th for p in self.probs(pcm16)) >= 2


def load(models_dir: Path, log=print) -> SileroVAD | None:
    p = Path(models_dir) / "stt" / "silero_vad.onnx"
    if not p.is_file():
        return None
    try:
        return SileroVAD(p)
    except Exception as e:  # noqa: BLE001
        from .winfix import dll_hint

        log(f"vad: silero failed to load ({e}); using loudness.{dll_hint(e)}")
        return None
