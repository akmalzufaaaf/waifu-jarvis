"""Waifu Jarvis entry point.

  python main.py                 full voice, in the console
  python main.py --text          type in, spoken replies
  python main.py --text --mute   type in, text out only (tests the brain without audio)
  python main.py --ui            open the window (the packaged .exe does this by default)

OmniRoute is started automatically if it isn't already running.
"""
from __future__ import annotations

import argparse
import sys
import time

from voiceagent.config import FROZEN, load_config
from voiceagent.controller import Controller, SetupError


class ConsoleEmitter:
    def __init__(self, echo_user: bool) -> None:
        self._open = False
        self._echo_user = echo_user  # typed input is already visible; spoken input is not

    def __call__(self, kind: str, text: str = "") -> None:
        if kind == "assistant_delta":
            if not self._open:
                print("assistant> ", end="", flush=True)
                self._open = True
            print(text, end="", flush=True)
            return
        if self._open:
            print()
            self._open = False
        if kind == "user":
            if self._echo_user:
                print(f"you> {text}")
        elif kind == "status":
            return
        elif kind == "assistant_end":
            return
        elif kind == "error":
            print(f"[error] {text}")
        elif kind == "provider_needed":
            print(
                "[setup] No AI provider is connected yet. Run:\n"
                "  omniroute setup --add-provider --provider groq --provider-name Groq --api-key YOUR_KEY --non-interactive\n"
                "or use the window app (python main.py --ui) and choose Settings > Connect a provider."
            )
        else:
            print(f"[{kind}] {text}")


def run_console(args: argparse.Namespace) -> int:
    cfg = load_config()
    voice = not args.text
    ctl = Controller(cfg, ConsoleEmitter(echo_user=voice), voice=voice, speak=not args.mute)
    try:
        ctl.start()
    except SetupError as exc:
        print(f"[setup] {exc}")
        if exc.needs_node:
            print("Install Node.js from https://nodejs.org (or run: winget install OpenJS.NodeJS.LTS), then run this again.")
        return 1

    try:
        if voice:
            print("Listening. Say 'stop' to cut me off. Ctrl+C to quit.")
            while True:
                time.sleep(1)
        print("Type a request. Ctrl+C to quit.")
        while True:
            text = input("you> ").strip()
            if text:
                ctl.submit_text(text)
                ctl.wait_idle()
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        ctl.shutdown()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", action="store_true", help="type instead of using the microphone")
    parser.add_argument("--mute", action="store_true", help="with --text, don't load or use TTS")
    parser.add_argument("--ui", action="store_true", help="open the window")
    args = parser.parse_args()

    if args.ui or (FROZEN and len(sys.argv) == 1):
        from voiceagent.ui import run_ui

        return run_ui()
    return run_console(args)


if __name__ == "__main__":
    sys.exit(main())
