"""Voice agent entry point.

  python main.py            talk to it (microphone + speaker)
  python main.py --text     type instead of speaking (replies are still spoken)
  python main.py --text --mute   type in, text out only (good for testing OmniRoute)
"""
from __future__ import annotations

import argparse
import queue
import threading

from voiceagent.agent import Agent
from dotenv import load_dotenv

from voiceagent.config import ROOT, load_config
from voiceagent.confirm import ConsoleConfirmer, VoiceConfirmer
from voiceagent.text_utils import is_stop_command


def start_worker(agent: Agent, cancel: threading.Event, say) -> queue.Queue:
    turns: queue.Queue[str] = queue.Queue()

    def work() -> None:
        while True:
            text = turns.get()
            cancel.clear()
            try:
                agent.run_turn(text, cancel)
            except Exception as exc:
                print(f"[error] {type(exc).__name__}: {exc}")
                say("Sorry, something went wrong.")

    threading.Thread(target=work, daemon=True).start()
    return turns


def run_text(args) -> None:
    cfg = load_config()
    speaker = None
    say = lambda _text: None  # noqa: E731
    if not args.mute:
        from voiceagent.audio_io import Speaker
        from voiceagent.tts import create_tts

        speaker = Speaker(create_tts(cfg))
        say = speaker.say
    agent = Agent(cfg, say, ConsoleConfirmer())
    cancel = threading.Event()
    print("Type a request. Ctrl+C to quit.")
    try:
        while True:
            text = input("you> ").strip()
            if text:
                agent.run_turn(text, cancel)
                if speaker:
                    speaker.wait_idle()
    except (KeyboardInterrupt, EOFError):
        print()


def run_voice() -> None:
    from voiceagent.audio_io import Listener, Speaker
    from voiceagent.stt import STT
    from voiceagent.tts import create_tts

    cfg = load_config()
    print("Loading speech models...")
    stt = STT(cfg)
    speaker = Speaker(create_tts(cfg))
    confirmer = VoiceConfirmer(speaker)
    cancel = threading.Event()
    agent = Agent(cfg, speaker.say, confirmer)
    turns = start_worker(agent, cancel, speaker.say)

    def on_barge_in() -> None:
        cancel.set()
        speaker.interrupt()

    listener = Listener(
        speaker,
        vad_aggressiveness=cfg.vad_aggressiveness,
        end_silence_ms=cfg.end_silence_ms,
        barge_in=cfg.barge_in,
        on_barge_in=on_barge_in,
    )
    speaker.say("I'm ready.")
    print("Listening. Say 'stop' to cut me off. Ctrl+C to quit.")
    try:
        for audio in listener.utterances():
            text = stt.transcribe(audio)
            if not text:
                continue
            print(f"you> {text}")
            if confirmer.offer(text):
                continue
            if is_stop_command(text):
                on_barge_in()
                continue
            turns.put(text)
    except KeyboardInterrupt:
        print()


def maybe_setup(force: bool) -> None:
    from voiceagent.setup_wizard import needs_setup, run_setup

    cfg = load_config()
    if not (force or needs_setup(cfg.api_key)):
        return
    if not run_setup(cfg.base_url):
        raise SystemExit("Setup incomplete. Run: python main.py --setup")
    load_dotenv(ROOT / ".env", override=True)  # pick up the new key


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", action="store_true", help="type instead of using the microphone")
    parser.add_argument("--mute", action="store_true", help="with --text, don't load or use TTS")
    parser.add_argument("--setup", action="store_true", help="connect free providers to OmniRoute")
    args = parser.parse_args()
    maybe_setup(args.setup)
    if args.text:
        run_text(args)
    else:
        run_voice()


if __name__ == "__main__":
    main()
