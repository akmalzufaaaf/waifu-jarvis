# Voice Agent

Speak a request. The assistant does the work with tools (shell, files, web) and answers out loud.

```
mic -> VAD -> faster-whisper (local STT) -> agent loop -> OmniRoute /v1 -> LLM
                                               |  tools: shell, files, web, open
speaker <- Kokoro or Piper (local TTS) <- sentence stream
```

Speech runs locally on the CPU. All reasoning goes through [OmniRoute](https://github.com/cheaper-inference/OmniRoute),
so prompts and any file or web content the agent reads are sent to the providers OmniRoute routes to.

## Setup (Windows, PowerShell)

Requires Python 3.11 or 3.12.

```powershell
cd voice-agent
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts\download_models.py      # Kokoro model + voices into .\models
copy .env.example .env                 # then edit .env
```

1. Install and start OmniRoute using its README, connect at least one provider, and create an API key in
   Dashboard -> API Keys. Put the key in `.env` as `OMNIROUTE_API_KEY`.
2. Test the brain with no audio:
   ```powershell
   python main.py --text --mute
   ```
3. Test typing in with spoken replies, then full voice:
   ```powershell
   python main.py --text
   python main.py
   ```

The first run downloads the Whisper model (`base.en`, about 150 MB).

## Routing

`voiceagent/router.py` picks an OmniRoute model ID per request:

| Request looks like | Model (default) |
|---|---|
| coding words | `auto/coding` |
| analysis, planning, setup words, or over 40 words | `auto/smart` |
| anything else | `auto/fast` |

A turn that needs 2 or more tool rounds switches to the complex model. Change the IDs in `.env`.
You can also set all three to `auto` and let OmniRoute decide.

## Safety model

The agent has real access to your machine, so tools are gated:

- Shell: only an allowlist of read-only commands runs silently. Anything with `; & | > < $ ( )` or a command outside the list asks you first. A few catastrophic commands (disk format and similar) are refused outright.
- Files: new files inside `WORK_DIR` are free. Overwriting, or writing outside `WORK_DIR`, asks. Reading paths that look sensitive (`.ssh`, `.env`, browser data) asks.
- Web: `fetch_url` refuses localhost and private network addresses. Web and file content is labelled untrusted for the model.
- Confirmations are generated from the actual command, then spoken. Answer "yes" or "no". No answer in 30 s counts as no.

This reduces risk but doesn't remove it. Prompt injection from web pages is a real threat. Use a limited Windows account or a VM if you want stronger isolation.

## Voice tips

- Say "stop" to cut the assistant off.
- `BARGE_IN=1` lets you interrupt by talking. Use headphones, or the assistant will hear itself.
- `WHISPER_MODEL=small.en` is more accurate but slower on your CPU.
- Swap voices with `KOKORO_VOICE` (see the voices in the Kokoro release).
- `TTS_BACKEND=piper` with `PIPER_MODEL=path\to\voice.onnx` uses Piper (`pip install piper-tts`). It starts a process per sentence, so it is slower to start than Kokoro here.

## Status

Tested here (Linux sandbox, no audio): routing, text cleanup and sentence splitting, safety rules, tool functions, and the streaming and tool-call loop against a fake OmniRoute server.

Not tested: microphone capture, VAD tuning, Whisper, Kokoro and Piper output, playback and barge-in, PowerShell command execution, and a real OmniRoute. Expect to tune `VAD_AGGRESSIVENESS`, `END_SILENCE_MS` and the Whisper model size on your machine.

## Not built yet

- Wake word (openWakeWord) so it only listens after a trigger phrase
- Browser automation (Playwright) and desktop control (screenshots, mouse, keyboard)
- Pocket TTS backend and a fine-tuned Piper voice
- Persistent memory across sessions
