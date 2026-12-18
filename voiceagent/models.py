"""Download the speech model files the first time they are needed."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import httpx

from .config import Config

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
Progress = Callable[[str, int, int], None]  # (file name, bytes done, bytes total or 0)


def _download(name: str, dest: Path, progress: Progress | None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with httpx.stream("GET", f"{BASE}/{name}", follow_redirects=True, timeout=120) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        done = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(name, done, total)
    tmp.replace(dest)


def ensure_models(cfg: Config, progress: Progress | None = None) -> None:
    if cfg.tts_backend != "kokoro":
        return
    for path in (cfg.kokoro_model, cfg.kokoro_voices):
        if not path.exists():
            _download(path.name, path, progress)
