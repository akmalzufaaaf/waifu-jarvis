"""Start, stop and set up a local OmniRoute server so the user doesn't have to."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

import httpx

from .config import Config

IS_WINDOWS = sys.platform == "win32"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
START_TIMEOUT_S = 90
NODE_WINGET_ID = "OpenJS.NodeJS.LTS"

# Providers with a free tier that work with a pasted API key. Verified against
# `omniroute providers available`. key_url is where the user creates the key.
PROVIDERS = [
    ("Groq (free, fast)", "groq", "Groq", "https://console.groq.com/keys"),
    ("Google Gemini (free)", "gemini", "Gemini", "https://aistudio.google.com/apikey"),
    ("OpenRouter (free models)", "openrouter", "OpenRouter", "https://openrouter.ai/keys"),
    ("Cerebras (free)", "cerebras", "Cerebras", "https://cloud.cerebras.ai"),
    ("NVIDIA NIM (free)", "nvidia", "NVIDIA", "https://build.nvidia.com"),
]


class OmniRouteError(Exception):
    """A problem the user can act on. The message is written for them."""


class NodeMissing(OmniRouteError):
    pass


def _tail(proc: subprocess.CompletedProcess, limit: int = 300) -> str:
    """The useful end of a failed command's output, without npm's upgrade notices."""
    text = (proc.stderr or "") + "\n" + (proc.stdout or "")
    lines = [l.strip() for l in text.splitlines() if l.strip() and "npm notice" not in l]
    errors = [l for l in lines if "error" in l.lower()]
    return " ".join(errors or lines)[-limit:]


def _run(argv: list[str], timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        argv,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
        creationflags=NO_WINDOW,
        stdin=subprocess.DEVNULL,
    )


def find_cli() -> str | None:
    found = shutil.which("omniroute")
    if found:
        return found
    if IS_WINDOWS:
        appdata = os.getenv("APPDATA")
        if appdata:
            candidate = Path(appdata) / "npm" / "omniroute.cmd"
            if candidate.exists():
                return str(candidate)
    return None


def find_npm() -> str | None:
    found = shutil.which("npm")
    if found:
        return found
    if IS_WINDOWS:
        for base in (os.getenv("ProgramFiles"), os.getenv("ProgramFiles(x86)")):
            if base and (Path(base) / "nodejs" / "npm.cmd").exists():
                return str(Path(base) / "nodejs" / "npm.cmd")
    return None


def install_node_with_winget() -> tuple[bool, str]:
    """Install Node.js LTS. The caller must have asked the user first."""
    if not shutil.which("winget"):
        return False, "winget isn't available. Install Node.js from https://nodejs.org and restart the app."
    proc = _run(
        ["winget", "install", "-e", "--id", NODE_WINGET_ID,
         "--accept-source-agreements", "--accept-package-agreements"],
        timeout=900,
    )
    if proc.returncode != 0:
        return False, f"Node.js install failed (exit code {proc.returncode}). Install it from https://nodejs.org."
    return True, "Node.js is installed. Close and reopen the app so it can find it."


class OmniRoute:
    def __init__(self, cfg: Config, emit: Callable[[str, str], None]) -> None:
        self.cfg = cfg
        self.emit = emit
        self.started_by_us = False
        parsed = urlparse(cfg.base_url)
        self.host = parsed.hostname or "localhost"
        self.port = parsed.port or 20128
        self.dashboard_url = f"{parsed.scheme}://{parsed.netloc}"

    # ---- state ----

    def is_up(self, timeout: float = 2.0) -> bool:
        try:
            r = httpx.get(
                self.cfg.base_url.rstrip("/") + "/models",
                headers={"Authorization": f"Bearer {self.cfg.api_key}"},
                timeout=timeout,
            )
            return r.status_code < 500
        except httpx.HTTPError:
            return False

    def has_provider(self) -> bool | None:
        """True/False if we can tell, None if the CLI isn't available."""
        cli = find_cli()
        if not cli:
            return None
        try:
            proc = _run([cli, "providers", "list"], timeout=60, env=self._env())
        except (subprocess.SubprocessError, OSError):
            return None
        if proc.returncode != 0:
            return None
        return "No providers configured" not in proc.stdout

    # ---- lifecycle ----

    def _env(self) -> dict:
        env = os.environ.copy()
        env.setdefault("OMNIROUTE_SERVER_HOST", "127.0.0.1")  # local only
        env["OMNIROUTE_BASE_URL"] = self.cfg.base_url
        return env

    def ensure_running(self) -> None:
        if self.is_up():
            self.emit("system", "OmniRoute is already running.")
            return
        if not self.cfg.omni_autostart:
            raise OmniRouteError("OmniRoute isn't running, and auto-start is turned off in settings.")
        if self.host not in LOCAL_HOSTS:
            raise OmniRouteError(f"Can't reach OmniRoute at {self.cfg.base_url}, and it isn't a local address.")

        cli = find_cli()
        if not cli:
            cli = self._install()
        self.emit("system", "Starting OmniRoute...")
        proc = _run(
            [cli, "serve", "--daemon", "--no-open", "--no-tray", "--port", str(self.port)],
            timeout=120,
            env=self._env(),
        )
        if proc.returncode != 0:
            raise OmniRouteError(f"OmniRoute failed to start. {_tail(proc)}")
        self.started_by_us = True

        deadline = time.monotonic() + START_TIMEOUT_S
        while time.monotonic() < deadline:
            if self.is_up():
                self.emit("system", "OmniRoute is ready.")
                return
            time.sleep(1)
        raise OmniRouteError("OmniRoute started but isn't answering yet. Try again in a minute.")

    def _install(self) -> str:
        npm = find_npm()
        if not npm:
            raise NodeMissing(
                "OmniRoute needs Node.js, which isn't installed on this computer."
            )
        if not self.cfg.omni_autoinstall:
            raise OmniRouteError("OmniRoute isn't installed, and auto-install is turned off in settings.")
        self.emit("system", "Installing OmniRoute. This happens once and takes a minute or two...")
        proc = _run(
            [npm, "install", "-g", "--ignore-scripts", "--include=optional", "omniroute"],
            timeout=900,
        )
        cli = find_cli()
        if proc.returncode != 0 or not cli:
            raise OmniRouteError(f"Installing OmniRoute failed. {_tail(proc)}")
        return cli

    def stop(self) -> None:
        if not self.started_by_us or not self.cfg.omni_stop_on_exit:
            return
        cli = find_cli()
        if cli:
            try:
                _run([cli, "stop", "--port", str(self.port)], timeout=30, env=self._env())
            except (subprocess.SubprocessError, OSError):
                pass
        self.started_by_us = False

    # ---- providers ----

    def add_provider(self, provider_id: str, name: str, api_key: str) -> tuple[bool, str]:
        cli = find_cli()
        if not cli:
            return False, "OmniRoute isn't installed yet."
        proc = _run(
            [cli, "setup", "--add-provider", "--provider", provider_id, "--provider-name", name,
             "--api-key", api_key, "--non-interactive"],
            timeout=120,
            env=self._env(),
        )
        if proc.returncode != 0:
            return False, _tail(proc) or "Could not add the provider."
        return True, f"{name} is connected."
