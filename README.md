<div align="center">

<img src="assets/icon.png" alt="waifu-jarvis" width="160" height="160" style="border-radius: 50%;">

# waifu-jarvis

**A local-first voice assistant that listens, works on your machine, and answers out loud.**

![Python](https://img.shields.io/badge/python-3.11%2B-blue?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)
![Status](https://img.shields.io/badge/status-early%20development-orange)
![Speech](https://img.shields.io/badge/speech-100%25%20local-success)

[Features](#features) • [How it works](#how-it-works) • [Quick start](#quick-start) • [Configuration](#configuration) • [Safety](#safety-model) • [Roadmap](#roadmap)

</div>

---

## Features

- **Voice in, voice out.** Speak a request and hear the answer, sentence by sentence as it is generated.
- **Local speech.** Speech-to-text (faster-whisper) and text-to-speech (Kokoro or Piper) run on your CPU. No audio leaves your machine.
- **Does real work.** Tools for shell commands, files, web search, page fetching, and opening files or apps.
- **Smart model routing.** Each request is sent to a fast, smart, or coding model through [OmniRoute](https://github.com/cheaper-inference/OmniRoute), with no extra LLM call for the routing decision.
- **Gated tools.** Read-only commands run silently. Anything risky is read back to you and waits for a spoken "yes" or "no".
- **Barge-in.** Say "stop" to cut the assistant off, or enable interruption by talking.
- **Text mode.** Type instead of speaking, with or without spoken replies, for testing.

## How it works

```
mic -> VAD -> faster-whisper (local STT) -> agent loop -> OmniRoute /v1 -> LLM
                                               |  tools: shell, files, web, open
speaker <- Kokoro or Piper (local TTS) <- sentence stream
```

All reasoning goes through OmniRoute, so prompts and any file or web content the agent reads are sent to the providers OmniRoute routes to. Speech processing stays local.

## Quick start

**Requirements:** Windows, PowerShell, Python 3.11 or newer, a microphone and speakers, and a running [OmniRoute](https://github.com/cheaper-inference/OmniRoute) instance with at least one provider connected.

```powershell
git clone https://github.com/akmalzufaaaf/waifu-jarvis.git
cd waifu-jarvis
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts\download_models.py      # Kokoro model + voices into .\models
copy .env.example .env                 # then edit .env
```

On first launch, a setup wizard connects free-tier providers to OmniRoute and saves the key to `.env`. Run it again any time with `python main.py --setup`. It needs your OmniRoute dashboard password, opens each provider's key page, and takes the key you paste. You sign up with each provider yourself. To add many providers at once, copy `providers.keys.example` to `providers.keys`, fill in the keys you have, and run `python scripts/add_providers.py`. To skip the wizard, create a key in the OmniRoute dashboard and set `OMNIROUTE_API_KEY` in `.env`.

### Run

```powershell
python main.py --text --mute   # type in, text out. Tests the brain with no audio
python main.py --text          # type in, spoken replies
python main.py                 # full voice
```

The first run downloads the Whisper model (`base.en`, about 150 MB).

## Configuration

All settings live in `.env`. See [`.env.example`](.env.example) for the full list.

| Variable | Default | Description |
|---|---|---|
| `OMNIROUTE_BASE_URL` | `http://localhost:20128/v1` | OpenAI-compatible OmniRoute endpoint |
| `OMNIROUTE_API_KEY` | `changeme` | Key from the OmniRoute dashboard |
| `MODEL_SIMPLE` / `MODEL_COMPLEX` / `MODEL_CODING` | `auto/fast` / `auto/smart` / `auto/coding` | Model IDs used by the router |
| `WHISPER_MODEL` | `base.en` | `small.en` is more accurate but slower |
| `TTS_BACKEND` | `kokoro` | `kokoro` or `piper` |
| `KOKORO_VOICE` | `af_heart` | Voice name from the Kokoro voices file |
| `BARGE_IN` | `0` | `1` lets you interrupt by speaking. Use headphones |
| `VAD_AGGRESSIVENESS` | `2` | Voice activity detection strictness |
| `END_SILENCE_MS` | `700` | Silence that ends an utterance |
| `WORK_DIR` | `workspace` | Folder where the agent can create files freely |

### Model routing

`voiceagent/router.py` picks a model per request:

| Request looks like | Model (default) |
|---|---|
| coding words | `auto/coding` |
| analysis, planning, setup words, or over 40 words | `auto/smart` |
| anything else | `auto/fast` |

A turn that needs two or more tool rounds switches to the complex model. You can also set all three to `auto` and let OmniRoute decide.

### Piper

To use Piper instead of Kokoro, run `pip install piper-tts`, then set `TTS_BACKEND=piper` and `PIPER_MODEL=path\to\voice.onnx`. Piper starts a process per sentence, so it is slower to start.

## Safety model

The agent has real access to your machine, so tools are gated:

| Tool | Runs silently | Asks first | Refused |
|---|---|---|---|
| Shell | Allowlisted read-only commands | Anything with `; & \| > < $ ( )` or outside the allowlist | Disk format and similar destructive commands |
| Files | Creating new files inside `WORK_DIR` | Overwriting, writing outside `WORK_DIR`, reading sensitive paths (`.ssh`, `.env`, browser data) | |
| Web | Search and fetch | | Localhost and private network addresses |

Confirmations are generated from the actual command and spoken. No answer within 30 seconds counts as "no". Web and file content is labelled untrusted for the model.

> [!WARNING]
> This reduces risk but does not remove it. Prompt injection from web pages is a real threat. Use a limited Windows account or a VM for stronger isolation.

## Project structure

```
waifu-jarvis/
├── main.py              # entry point (voice and text modes)
├── scripts/             # model download helper
├── voiceagent/
│   ├── agent.py         # streaming agent and tool-call loop
│   ├── router.py        # model selection
│   ├── tools.py         # shell, files, web, open
│   ├── safety.py        # confirmation rules
│   ├── confirm.py       # spoken and console confirmations
│   ├── stt.py           # faster-whisper
│   ├── audio_io.py      # microphone, VAD, playback
│   └── tts/             # Kokoro and Piper backends
└── workspace/           # default agent working folder (git-ignored)
```

## Status

Early development. Tested so far, in a Linux sandbox without audio: routing, text cleanup and sentence splitting, safety rules, tool functions, and the streaming and tool-call loop against a fake OmniRoute server.

Not yet tested: microphone capture, VAD tuning, Whisper, Kokoro and Piper output, playback and barge-in, PowerShell command execution, and a real OmniRoute. Expect to tune `VAD_AGGRESSIVENESS`, `END_SILENCE_MS`, and the Whisper model size for your machine.

## Roadmap

- [ ] Wake word (openWakeWord) so it listens only after a trigger phrase
- [ ] Browser automation (Playwright)
- [ ] Desktop control (screenshots, mouse, keyboard)
- [ ] Pocket TTS backend and a fine-tuned Piper voice
- [ ] Persistent memory across sessions
- [ ] Waifu persona and voice customization

## Contributing

Issues and pull requests are welcome. Open an issue first for larger changes.

## Acknowledgements

[faster-whisper](https://github.com/SYSTRAN/faster-whisper) • [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) • [Piper](https://github.com/rhasspy/piper) • [OmniRoute](https://github.com/cheaper-inference/OmniRoute)
