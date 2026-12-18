"""Pick an OmniRoute model ID for a request.

Cheap heuristics only (no extra LLM call, so no added latency):
- coding words        -> MODEL_CODING   (e.g. auto/coding)
- complex-task words  -> MODEL_COMPLEX  (e.g. auto/smart)
- everything else     -> MODEL_SIMPLE   (e.g. auto/fast)
The agent also escalates to MODEL_COMPLEX when a turn needs many tool rounds.
"""
from __future__ import annotations

import re

from .config import Config

_CODING = re.compile(
    r"\b(code|coding|script|program|debug|refactor|implement|function|class|bug|"
    r"repo|repository|git|python|javascript|typescript|compile|stack ?trace|exception)\b",
    re.I,
)
_COMPLEX = re.compile(
    r"\b(analy[sz]e|research|compare|plan|design|architecture|summari[sz]e|"
    r"step by step|in depth|detailed|investigate|install|set ?up|configure|"
    r"organi[sz]e|migrate|why)\b",
    re.I,
)
_LONG_REQUEST_WORDS = 40


def choose_model(text: str, cfg: Config, escalated: bool = False) -> str:
    if _CODING.search(text):
        return cfg.model_coding
    if escalated or _COMPLEX.search(text) or len(text.split()) > _LONG_REQUEST_WORDS:
        return cfg.model_complex
    return cfg.model_simple
