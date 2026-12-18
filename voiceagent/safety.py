"""Decide when a tool action needs the user's explicit confirmation."""
from __future__ import annotations

import re
from pathlib import Path

# Commands that only read state. Anything else needs confirmation.
_SAFE_SHELL = re.compile(
    r"^\s*(dir|ls|pwd|echo|type|cat|whoami|hostname|date|get-date|get-childitem|"
    r"get-content|get-location|where|which|tasklist|ipconfig|systeminfo|"
    r"git\s+(status|log|diff|branch|show)|python\s+--version|pip\s+list)\b",
    re.IGNORECASE,
)
# Any shell syntax that can chain, redirect or substitute disqualifies auto-run.
_SHELL_META = re.compile(r"[;&|<>`$(){}\n]")

# Refused outright, even with confirmation.
_CATASTROPHIC = re.compile(
    r"(\bformat\s+[a-z]:|\bdiskpart\b|\bmkfs\b|rm\s+-rf\s+/(\s|$)|"
    r"\bdel\s+/[sfq].*\b[a-z]:\\\s*$|remove-item\b.*-recurse.*\b[a-z]:\\\s*$|"
    r"\bbcdedit\b|\bcipher\s+/w)",
    re.IGNORECASE,
)

_SENSITIVE_PARTS = {
    ".ssh", ".aws", ".gnupg", ".azure", ".kube", ".docker",
    "login data", "cookies", "web data", "credentials", "id_rsa", "id_ed25519",
}
_SENSITIVE_NAMES = re.compile(r"(^\.env($|\.)|secret|password|\.pem$|\.pfx$|\.kdbx$)", re.IGNORECASE)


def shell_is_catastrophic(command: str) -> bool:
    return bool(_CATASTROPHIC.search(command))


def shell_needs_confirm(command: str) -> bool:
    return not (_SAFE_SHELL.match(command) and not _SHELL_META.search(command))


def is_sensitive_path(path: Path) -> bool:
    parts = {p.lower() for p in path.parts}
    if parts & _SENSITIVE_PARTS:
        return True
    return bool(_SENSITIVE_NAMES.search(path.name))


def is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False
