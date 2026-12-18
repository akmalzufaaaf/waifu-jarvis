from __future__ import annotations

from ..config import Config
from .base import TTS


def create_tts(cfg: Config) -> TTS:
    if cfg.tts_backend == "kokoro":
        from .kokoro_backend import KokoroTTS

        return KokoroTTS(cfg)
    if cfg.tts_backend == "piper":
        from .piper_backend import PiperTTS

        return PiperTTS(cfg)
    raise ValueError(f"Unknown TTS_BACKEND '{cfg.tts_backend}'. Use 'kokoro' or 'piper'.")


__all__ = ["TTS", "create_tts"]
