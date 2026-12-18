from __future__ import annotations

import numpy as np

from ..config import Config


class KokoroTTS:
    def __init__(self, cfg: Config) -> None:
        from kokoro_onnx import Kokoro

        for p in (cfg.kokoro_model, cfg.kokoro_voices):
            if not p.exists():
                raise FileNotFoundError(
                    f"Missing {p}. Run: python scripts/download_models.py"
                )
        self.kokoro = Kokoro(str(cfg.kokoro_model), str(cfg.kokoro_voices))
        self.voice = cfg.kokoro_voice
        self.speed = cfg.kokoro_speed
        self.lang = cfg.kokoro_lang

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        samples, sample_rate = self.kokoro.create(
            text, voice=self.voice, speed=self.speed, lang=self.lang
        )
        return np.asarray(samples, dtype=np.float32), int(sample_rate)
