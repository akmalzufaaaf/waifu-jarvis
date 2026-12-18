from __future__ import annotations

import re

import numpy as np

from .config import Config


class STT:
    """faster-whisper on CPU (int8). Model files download on first run."""

    def __init__(self, cfg: Config) -> None:
        from faster_whisper import WhisperModel

        self.language = cfg.whisper_language
        self.model = WhisperModel(
            cfg.whisper_model,
            device="cpu",
            compute_type="int8",
            cpu_threads=cfg.whisper_threads,
        )

    def transcribe(self, audio: np.ndarray) -> str:
        segments, _ = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=1,
            vad_filter=False,
            condition_on_previous_text=False,
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        return text if re.search(r"\w", text) else ""
