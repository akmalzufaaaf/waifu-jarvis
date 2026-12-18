"""Turn streamed LLM text into short, speakable sentences."""
from __future__ import annotations

import re

_URL = re.compile(r"https?://\S+")
_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\uFE0F]",
)
_MD_CHARS = re.compile(r"[*_#>~`|]")
_BULLET = re.compile(r"^\s*(?:[-•]|\d+[.)])\s+", re.MULTILINE)
_BOUNDARY = re.compile(r"[.!?…]+[\"')\]]*\s+|\n+")

MIN_SENTENCE_CHARS = 12


def clean_for_speech(text: str) -> str:
    text = _URL.sub("", text)
    text = _EMOJI.sub("", text)
    text = _BULLET.sub("", text)
    text = _MD_CHARS.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def _first_boundary(buf: str) -> int:
    for m in _BOUNDARY.finditer(buf):
        if m.end() >= MIN_SENTENCE_CHARS:
            return m.end()
    return -1


class SentenceSplitter:
    """Feed LLM deltas in, get cleaned sentences out. Code fences are skipped."""

    def __init__(self) -> None:
        self.buf = ""
        self.in_code = False

    def feed(self, delta: str) -> list[str]:
        self.buf += delta
        raw: list[str] = []
        while True:
            fence = self.buf.find("```")
            if self.in_code:
                if fence == -1:
                    # Keep up to two trailing backticks: the closing fence may be split across chunks.
                    self.buf = self.buf[-2:] if self.buf.endswith(("`", "``")) else ""
                    break
                self.buf = self.buf[fence + 3 :]
                self.in_code = False
                continue
            end = _first_boundary(self.buf)
            if fence != -1 and (end == -1 or fence < end):
                before = self.buf[:fence]
                if before.strip():
                    raw.append(before)
                self.buf = self.buf[fence + 3 :]
                self.in_code = True
                continue
            if end == -1:
                break
            raw.append(self.buf[:end])
            self.buf = self.buf[end:]
        return [c for c in (clean_for_speech(s) for s in raw) if c]

    def flush(self) -> list[str]:
        rest = "" if self.in_code else clean_for_speech(self.buf)
        self.buf = ""
        self.in_code = False
        return [rest] if rest else []


_YES = re.compile(r"\b(yes|yeah|yep|yup|sure|ok|okay|confirm|go ahead|do it|proceed)\b", re.I)
_NO = re.compile(r"\b(no|nope|don'?t|do not|stop|cancel|abort|never|negative)\b", re.I)


def is_yes(text: str) -> bool:
    return bool(_YES.search(text)) and not _NO.search(text)


_STOP = re.compile(r"^\W*(stop|cancel|never ?mind|be quiet|shut up|quiet)\W*$", re.I)


def is_stop_command(text: str) -> bool:
    return bool(_STOP.match(text))
