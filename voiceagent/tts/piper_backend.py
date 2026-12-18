"""Piper backend via the `piper` command line (pip install piper-tts).

It starts a new process per sentence, so each sentence has about a second of
extra startup delay. Use it as a fallback or for a fine-tuned voice; for lowest
latency, switch to the in-process Piper Python API once you've confirmed which
version you installed.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

from ..config import Config


class PiperTTS:
    def __init__(self, cfg: Config) -> None:
        if getattr(sys, "frozen", False):
            raise RuntimeError("The Piper backend isn't available in the packaged app. Use Kokoro, or run from source.")
        if not cfg.piper_model or not Path(cfg.piper_model).exists():
            raise FileNotFoundError("Set PIPER_MODEL in .env to a downloaded Piper .onnx voice file.")
        self.model = cfg.piper_model

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.wav"
            subprocess.run(
                [sys.executable, "-m", "piper", "-m", self.model, "-f", str(out)],
                input=text.encode("utf-8"),
                check=True,
                capture_output=True,
            )
            with wave.open(str(out), "rb") as w:
                rate = w.getframerate()
                pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        return pcm.astype(np.float32) / 32768.0, rate
