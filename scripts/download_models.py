"""Download the Kokoro ONNX model and voices into the data folder's models directory."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from voiceagent.config import load_config  # noqa: E402
from voiceagent.models import ensure_models  # noqa: E402


def main() -> int:
    last = {"name": ""}

    def progress(name: str, done: int, total: int) -> None:
        pct = f"{done * 100 // total}%" if total else f"{done >> 20} MB"
        end = "\n" if total and done >= total else "\r"
        print(f"{name}: {pct}   ", end=end, flush=True)
        last["name"] = name

    ensure_models(load_config(), progress)
    print("Models ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
