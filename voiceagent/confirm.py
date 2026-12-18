"""Yes/no confirmation for risky actions, by voice or by keyboard."""
from __future__ import annotations

import queue
import threading

from .text_utils import is_yes


class VoiceConfirmer:
    """Speaks the question; the next transcribed utterance is the answer."""

    def __init__(self, speaker, timeout: float = 30.0) -> None:
        self.speaker = speaker
        self.timeout = timeout
        self._answers: queue.Queue[str] = queue.Queue()
        self._waiting = threading.Event()

    def ask(self, question: str) -> bool:
        while not self._answers.empty():
            self._answers.get_nowait()
        print(f"[confirm] {question}")
        self._waiting.set()
        self.speaker.say(f"{question} Say yes or no.")
        try:
            reply = self._answers.get(timeout=self.timeout)
        except queue.Empty:
            return False
        finally:
            self._waiting.clear()
        return is_yes(reply)

    def offer(self, transcript: str) -> bool:
        """Called by the main loop. Returns True if the transcript was an answer."""
        if self._waiting.is_set():
            self._answers.put(transcript)
            return True
        return False


class ConsoleConfirmer:
    def ask(self, question: str) -> bool:
        return input(f"[confirm] {question} [y/N] ").strip().lower() in {"y", "yes"}

    def offer(self, transcript: str) -> bool:
        return False
