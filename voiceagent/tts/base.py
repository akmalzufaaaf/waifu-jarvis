from __future__ import annotations

from typing import Protocol

import numpy as np


class TTS(Protocol):
    """A TTS backend turns one short piece of text into mono float32 audio."""

    def synthesize(self, text: str) -> tuple[np.ndarray, int]:
        """Return (samples in [-1, 1], sample_rate)."""
        ...
