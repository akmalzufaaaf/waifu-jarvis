"""Runs the whole assistant. The console and the window are two front ends for this."""
from __future__ import annotations

import queue
import threading
import time
from typing import Callable

from .agent import Agent
from .config import Config
from .confirm import ConsoleConfirmer, ShowDialog, VoiceConfirmer
from .models import ensure_models
from .omniroute import NodeMissing, OmniRoute, OmniRouteError
from .text_utils import is_stop_command

Emit = Callable[[str, str], None]


class SetupError(Exception):
    """Startup can't continue until the user does something. `needs_node` offers a Node.js install."""

    def __init__(self, message: str, needs_node: bool = False) -> None:
        super().__init__(message)
        self.needs_node = needs_node


class Controller:
    """Event kinds sent to `emit`:
    status (starting|listening|thinking|speaking|idle), system, user, assistant_delta,
    assistant_end, tool, error, provider_needed.
    """

    def __init__(
        self,
        cfg: Config,
        emit: Emit,
        *,
        voice: bool,
        speak: bool,
        show_confirm: ShowDialog | None = None,
    ) -> None:
        self.cfg = cfg
        self.emit = emit
        self.voice = voice
        self.speak = speak or voice
        self.show_confirm = show_confirm
        self.omni = OmniRoute(cfg, emit)
        self.speaker = None
        self.listener = None
        self.agent: Agent | None = None
        self.confirmer = None
        self._turns: queue.Queue[str] = queue.Queue()
        self._cancel = threading.Event()
        self._status = ""
        self._stopping = threading.Event()

    # ---- startup ----

    def start(self) -> None:
        self._set_status("starting")
        try:
            self.omni.ensure_running()
        except NodeMissing as exc:
            raise SetupError(str(exc), needs_node=True) from exc
        except OmniRouteError as exc:
            raise SetupError(str(exc)) from exc

        if self.speak:
            self.emit("system", "Preparing the voice...")
            ensure_models(self.cfg, self._on_download)
            from .audio_io import Speaker
            from .tts import create_tts

            self.speaker = Speaker(create_tts(self.cfg))

        stt = None
        if self.voice:
            self.emit("system", "Loading speech recognition (the first run downloads it)...")
            from .stt import STT

            stt = STT(self.cfg)

        if self.voice or self.show_confirm:
            self.confirmer = VoiceConfirmer(self.speaker, show_dialog=self.show_confirm)
        else:
            self.confirmer = ConsoleConfirmer()

        say = self.speaker.say if self.speaker else (lambda _t: None)
        self.agent = Agent(self.cfg, say, self.confirmer, self.emit)
        threading.Thread(target=self._work, daemon=True).start()
        threading.Thread(target=self._monitor, daemon=True).start()

        if self.voice:
            from .audio_io import Listener

            self.listener = Listener(
                self.speaker,
                vad_aggressiveness=self.cfg.vad_aggressiveness,
                end_silence_ms=self.cfg.end_silence_ms,
                barge_in=self.cfg.barge_in,
                on_barge_in=self.stop_speaking,
            )
            threading.Thread(target=self._listen, args=(stt,), daemon=True).start()

        if self.omni.has_provider() is False:
            self.emit("provider_needed", "")
        self._set_status("idle")
        self.emit("system", "Ready." if not self.voice else "Ready. Just start talking.")
        if self.speaker and self.voice:
            self.speaker.say("I'm ready.")

    def _on_download(self, name: str, done: int, total: int) -> None:
        pct = f" {done * 100 // total}%" if total else ""
        self.emit("system", f"Downloading {name}{pct}")

    # ---- input ----

    def submit_text(self, text: str) -> None:
        text = text.strip()
        if not text or self.agent is None:
            return
        if self.confirmer and self.confirmer.offer(text):
            return
        self.emit("user", text)
        if is_stop_command(text):
            self.stop_speaking()
            return
        self._turns.put(text)

    def stop_speaking(self) -> None:
        self._cancel.set()
        if self.speaker:
            self.speaker.interrupt()

    def set_mic(self, enabled: bool) -> None:
        if self.listener:
            self.listener.paused = not enabled

    def wait_idle(self) -> None:
        self._turns.join()
        if self.speaker:
            self.speaker.wait_idle()

    def shutdown(self) -> None:
        self._stopping.set()
        self.stop_speaking()
        self.omni.stop()

    # ---- threads ----

    def _work(self) -> None:
        while True:
            text = self._turns.get()
            self._cancel.clear()
            try:
                assert self.agent is not None
                self.agent.run_turn(text, self._cancel)
            except Exception as exc:
                self.emit("error", f"Something went wrong: {type(exc).__name__}: {exc}")
                if self.speaker:
                    self.speaker.say("Sorry, something went wrong.")
            finally:
                self._turns.task_done()

    def _listen(self, stt) -> None:
        assert self.listener is not None
        try:
            for audio in self.listener.utterances():
                text = stt.transcribe(audio)
                if text:
                    self.submit_text(text)
        except Exception as exc:
            self.emit("error", f"The microphone stopped working: {exc}")

    def _monitor(self) -> None:
        while not self._stopping.is_set():
            if self._turns.unfinished_tasks > 0:
                state = "speaking" if self.speaker and self.speaker.is_busy else "thinking"
            elif self.speaker and self.speaker.is_busy:
                state = "speaking"
            elif self.listener and not self.listener.paused:
                state = "listening"
            else:
                state = "idle"
            self._set_status(state)
            time.sleep(0.2)

    def _set_status(self, state: str) -> None:
        if state != self._status:
            self._status = state
            self.emit("status", state)
