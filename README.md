# Waifu Jarvis

Speak a request. The assistant does the work with tools (shell, files, web) and answers out loud.
Speech recognition and speech output run on your PC. The thinking goes through
[OmniRoute](https://github.com/cheaper-inference/OmniRoute), which routes to free AI providers.
The app starts OmniRoute for you.

```
mic -> VAD -> faster-whisper (local) -> agent -> OmniRoute -> LLM
                                          | tools: shell, files, web, open
speaker <- Kokoro (local) <- sentence stream
```

## For users (Windows app)

1. Unzip `WaifuJarvis-windows.zip` and run `WaifuJarvis\WaifuJarvis.exe`.
2. First run, the app sets itself up:
   - Installs OmniRoute. This needs [Node.js](https://nodejs.org). If it is missing, the app offers to install it for you.
   - Downloads the voice (a few hundred MB, once).
   - Asks you to connect one AI provider: pick one, open its page to create a free key, paste the key. No account on this app is needed.
3. Talk. Say "stop" to cut it off. Type in the box if you prefer.

Settings (voice, models, interrupt-by-speaking) are in the window. Files live in `%APPDATA%\WaifuJarvis`.

## For developers

Requires Python 3.11 or 3.12. OmniRoute needs Node.js 22.22.2+ (below 23) or 24+ (below 27).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts\download_models.py     # optional: the app also downloads these when needed

python main.py --text --mute          # type in, text out. Tests the brain with no audio
python main.py --text                 # type in, spoken replies
python main.py                        # full voice in the console
python main.py --ui                   # the window
```

All four start OmniRoute automatically if it isn't running, and stop it on exit (only if they started it).
An OmniRoute you started yourself is never touched. Set `OMNIROUTE_AUTOSTART=0` to turn this off.

When running from source, settings come from `.env` in the project folder (copy `.env.example`).
OmniRoute is started bound to `127.0.0.1`, so other devices on your network can't reach it.

### Build the .exe

On Windows: `.\build_exe.ps1`, then run `dist\WaifuJarvis\WaifuJarvis.exe`.
Or run the **Build Windows app** workflow in GitHub Actions (Actions tab, Run workflow) and download the artifact.
The build is a folder, not a single file, because a single file would unpack hundreds of MB on every launch.

### Where to customize

| To change | Edit |
|---|---|
| Which model handles which request | `voiceagent/router.py`, or the three `MODEL_*` settings |
| What the assistant can do | `voiceagent/tools.py` (add a spec to `TOOL_SPECS` and a `_name` method) |
| What needs confirmation | `voiceagent/safety.py` |
| Personality and reply style | `_system_prompt` in `voiceagent/agent.py` |
| Voice | `KOKORO_VOICE`, or add a backend in `voiceagent/tts/` |
| The window | `voiceagent/ui.py` |
| Starting and setting up OmniRoute | `voiceagent/omniroute.py` |

`voiceagent/controller.py` runs everything, and both the console (`main.py`) and the window (`ui.py`) are front ends for it.

## Routing

`voiceagent/router.py` picks an OmniRoute model ID per request:

| Request looks like | Model (default) |
|---|---|
| coding words | `auto/coding` |
| analysis, planning, setup words, or over 40 words | `auto/smart` |
| anything else | `auto/fast` |

A turn that needs 2 or more tool rounds switches to the complex model.

## Safety model

The agent has real access to your machine, so tools are gated:

- Shell: only an allowlist of read-only commands runs silently. Chained or redirected commands, and anything outside the list, ask first. A few catastrophic commands are refused.
- Files: new files inside the workspace folder are free. Overwriting, or writing outside it, asks. Reading paths that look sensitive (`.ssh`, `.env`, browser data) asks.
- Web: `fetch_url` refuses local and private network addresses. Web and file content is labelled untrusted for the model.
- Confirmations appear as a dialog and are spoken. Click Yes/No or say it. No answer in 45 seconds counts as no.
- Anything the agent reads is sent to the AI providers behind OmniRoute.

This reduces risk but doesn't remove it. Prompt injection from web pages is a real threat.

## Status

Tested on Linux without audio hardware or a display:
- OmniRoute auto-install detection, start, reuse of a running server, provider add, and stop on exit (against the real OmniRoute CLI, v3.8.55)
- Routing, sentence splitting, safety rules, tools, and the streaming tool-call loop
- Window logic with mocked widgets

Not tested yet:
- The window itself, on a real display
- Microphone capture, Whisper, Kokoro output, playback, interrupting
- PowerShell commands, the Node.js winget install, and the PyInstaller build on Windows
- A real provider answering a request (no key was available)

## Known limits

- Node.js is not bundled. The app installs OmniRoute with it, so it must exist on the PC (the app offers to install it).
- The Piper voice backend works from source only, not in the .exe.
- Not built yet: wake word, browser and desktop control, memory across sessions, a proper installer (Setup.exe).
