from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _path(value: str) -> Path:
    p = Path(value).expanduser()
    return p if p.is_absolute() else ROOT / p


@dataclass(frozen=True)
class Config:
    base_url: str
    api_key: str
    model_simple: str
    model_complex: str
    model_coding: str

    whisper_model: str
    whisper_language: str | None
    whisper_threads: int

    tts_backend: str
    kokoro_model: Path
    kokoro_voices: Path
    kokoro_voice: str
    kokoro_speed: float
    kokoro_lang: str
    piper_model: str

    barge_in: bool
    vad_aggressiveness: int
    end_silence_ms: int

    work_dir: Path
    max_steps: int
    shell_timeout: int
    history_messages: int


def load_config() -> Config:
    load_dotenv(ROOT / ".env")
    g = os.getenv
    language = g("WHISPER_LANGUAGE", "en").strip() or None
    cfg = Config(
        base_url=g("OMNIROUTE_BASE_URL", "http://localhost:20128/v1"),
        api_key=g("OMNIROUTE_API_KEY", "changeme"),
        model_simple=g("MODEL_SIMPLE", "auto/fast"),
        model_complex=g("MODEL_COMPLEX", "auto/smart"),
        model_coding=g("MODEL_CODING", "auto/coding"),
        whisper_model=g("WHISPER_MODEL", "base.en"),
        whisper_language=language,
        whisper_threads=int(g("WHISPER_THREADS", "4")),
        tts_backend=g("TTS_BACKEND", "kokoro").strip().lower(),
        kokoro_model=_path(g("KOKORO_MODEL", "models/kokoro-v1.0.onnx")),
        kokoro_voices=_path(g("KOKORO_VOICES", "models/voices-v1.0.bin")),
        kokoro_voice=g("KOKORO_VOICE", "af_heart"),
        kokoro_speed=float(g("KOKORO_SPEED", "1.0")),
        kokoro_lang=g("KOKORO_LANG", "en-us"),
        piper_model=g("PIPER_MODEL", ""),
        barge_in=_flag("BARGE_IN", "0"),
        vad_aggressiveness=int(g("VAD_AGGRESSIVENESS", "2")),
        end_silence_ms=int(g("END_SILENCE_MS", "700")),
        work_dir=_path(g("WORK_DIR", "workspace")),
        max_steps=int(g("MAX_STEPS", "8")),
        shell_timeout=int(g("SHELL_TIMEOUT", "60")),
        history_messages=int(g("HISTORY_MESSAGES", "30")),
    )
    cfg.work_dir.mkdir(parents=True, exist_ok=True)
    return cfg
