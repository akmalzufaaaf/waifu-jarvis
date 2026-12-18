"""Microphone listening (VAD-based) and speaker playback with interruption."""
from __future__ import annotations

import collections
import queue
import threading
import time
from typing import Callable, Iterator

import numpy as np

SAMPLE_RATE = 16000
FRAME_MS = 30
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000  # 480 samples = 960 bytes of int16


class Speaker:
    """Synthesizes sentences ahead of playback so there are no gaps between them."""

    def __init__(self, tts, tail_s: float = 0.5) -> None:
        self.tts = tts
        self.tail_s = tail_s
        self._text_q: queue.Queue = queue.Queue()
        self._audio_q: queue.Queue = queue.Queue(maxsize=3)
        self._lock = threading.Lock()
        self._pending = 0
        self._gen = 0
        self._last_end = 0.0
        threading.Thread(target=self._synth_loop, daemon=True).start()
        threading.Thread(target=self._play_loop, daemon=True).start()

    def say(self, text: str) -> None:
        with self._lock:
            self._pending += 1
            gen = self._gen
        self._text_q.put((gen, text))

    def interrupt(self) -> None:
        import sounddevice as sd

        with self._lock:
            self._gen += 1
        sd.stop()

    @property
    def is_busy(self) -> bool:
        with self._lock:
            if self._pending > 0:
                return True
        return time.monotonic() - self._last_end < self.tail_s

    def wait_idle(self, timeout: float | None = None) -> None:
        start = time.monotonic()
        while self.is_busy:
            if timeout is not None and time.monotonic() - start > timeout:
                return
            time.sleep(0.05)

    def _done(self) -> None:
        with self._lock:
            self._pending = max(0, self._pending - 1)
            self._last_end = time.monotonic()

    def _current(self, gen: int) -> bool:
        with self._lock:
            return gen == self._gen

    def _synth_loop(self) -> None:
        while True:
            gen, text = self._text_q.get()
            if not self._current(gen):
                self._done()
                continue
            try:
                samples, rate = self.tts.synthesize(text)
            except Exception as exc:  # keep the loop alive if one sentence fails
                print(f"[tts error] {exc}")
                self._done()
                continue
            self._audio_q.put((gen, samples, rate))

    def _play_loop(self) -> None:
        import sounddevice as sd

        while True:
            gen, samples, rate = self._audio_q.get()
            if self._current(gen):
                try:
                    sd.play(samples, rate)
                    sd.wait()
                except Exception as exc:
                    print(f"[playback error] {exc}")
            self._done()


class Listener:
    """Always-on microphone. Yields one float32 array per spoken utterance."""

    START_FRAMES = 3  # about 90 ms of speech to start
    BARGE_IN_FRAMES = 14  # about 420 ms of speech to interrupt the assistant
    PRE_ROLL_FRAMES = 10
    MIN_SPEECH_FRAMES = 8
    MAX_UTTERANCE_S = 30

    def __init__(
        self,
        speaker: Speaker,
        vad_aggressiveness: int = 2,
        end_silence_ms: int = 700,
        barge_in: bool = False,
        on_barge_in: Callable[[], None] | None = None,
    ) -> None:
        import webrtcvad

        self.vad = webrtcvad.Vad(vad_aggressiveness)
        self.speaker = speaker
        self.end_frames = max(1, end_silence_ms // FRAME_MS)
        self.barge_in = barge_in
        self.on_barge_in = on_barge_in
        self.paused = False  # set True to ignore the microphone
        self._q: queue.Queue[bytes] = queue.Queue(maxsize=400)

    def _callback(self, indata, frames, time_info, status) -> None:
        try:
            self._q.put_nowait(bytes(indata))
        except queue.Full:
            pass

    def utterances(self) -> Iterator[np.ndarray]:
        import sounddevice as sd

        pre: collections.deque[bytes] = collections.deque(maxlen=self.PRE_ROLL_FRAMES)
        buf: list[bytes] = []
        in_speech = False
        run = 0
        silence = 0
        speech_frames = 0
        max_frames = self.MAX_UTTERANCE_S * 1000 // FRAME_MS

        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=FRAME_SAMPLES,
            callback=self._callback,
        ):
            while True:
                frame = self._q.get()
                if len(frame) != FRAME_SAMPLES * 2:
                    continue
                busy = self.speaker.is_busy if self.speaker else False
                if self.paused or (busy and not self.barge_in):
                    pre.clear()
                    buf, in_speech, run, silence, speech_frames = [], False, 0, 0, 0
                    continue

                speech = self.vad.is_speech(frame, SAMPLE_RATE)
                if not in_speech:
                    pre.append(frame)
                    run = run + 1 if speech else 0
                    needed = self.BARGE_IN_FRAMES if busy else self.START_FRAMES
                    if run >= needed:
                        if busy and self.on_barge_in:
                            self.on_barge_in()
                        in_speech = True
                        buf = list(pre)
                        silence = 0
                        speech_frames = run
                    continue

                buf.append(frame)
                if speech:
                    silence = 0
                    speech_frames += 1
                else:
                    silence += 1
                if silence >= self.end_frames or len(buf) >= max_frames:
                    if speech_frames >= self.MIN_SPEECH_FRAMES:
                        pcm = np.frombuffer(b"".join(buf), dtype=np.int16)
                        yield pcm.astype(np.float32) / 32768.0
                    pre.clear()
                    buf, in_speech, run, silence, speech_frames = [], False, 0, 0, 0
