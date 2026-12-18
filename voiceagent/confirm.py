"""Yes/no confirmation for risky actions, by voice, by dialog, or by keyboard."""
from __future__ import annotations

import queue
import threading
from typing import Callable

from .text_utils import is_yes

# show_dialog(question, answer) displays Yes/No buttons. The buttons call answer("yes")
# or answer("no"). It returns a function that closes the dialog.
ShowDialog = Callable[[str, Callable[[str], None]], Callable[[], None]]


class VoiceConfirmer:
    """Asks out loud (if a speaker exists) and optionally with a dialog.

    The first answer wins: a button press, or the next transcribed utterance.
    """

    def __init__(self, speaker=None, timeout: float = 45.0, show_dialog: ShowDialog | None = None) -> None:
        self.speaker = speaker
        self.timeout = timeout
        self.show_dialog = show_dialog
        self._answers: queue.Queue[str] = queue.Queue()
        self._waiting = threading.Event()

    def ask(self, question: str) -> bool:
        while not self._answers.empty():
            self._answers.get_nowait()
        print(f"[confirm] {question}")
        self._waiting.set()
        close = None
        if self.show_dialog:
            close = self.show_dialog(question, self._answers.put)
        if self.speaker:
            self.speaker.say(f"{question} Say yes or no.")
        try:
            reply = self._answers.get(timeout=self.timeout)
        except queue.Empty:
            return False
        finally:
            self._waiting.clear()
            if close:
                close()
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
