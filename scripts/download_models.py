"""Download the Kokoro ONNX model and voices into ./models."""
from __future__ import annotations

import sys
from pathlib import Path

import httpx

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
FILES = ["kokoro-v1.0.onnx", "voices-v1.0.bin"]
DEST = Path(__file__).resolve().parent.parent / "models"


def main() -> int:
    DEST.mkdir(exist_ok=True)
    for name in FILES:
        target = DEST / name
        if target.exists():
            print(f"{name}: already present")
            continue
        print(f"{name}: downloading...")
        tmp = target.with_suffix(target.suffix + ".part")
        with httpx.stream("GET", f"{BASE}/{name}", follow_redirects=True, timeout=120) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_bytes(1 << 20):
                    f.write(chunk)
        tmp.rename(target)
        print(f"{name}: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
