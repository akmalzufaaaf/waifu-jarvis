"""Bulk-add provider keys to OmniRoute from a file.

Put one `provider_id=api_key` per line in providers.keys (git-ignored), e.g.

    groq=gsk_...
    gemini=AIza...
    openrouter=sk-or-...

Then run:  python scripts/add_providers.py
Valid keys are connected and activated; rejected ones are skipped. Lines starting with # are ignored.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from voiceagent.config import load_config  # noqa: E402
from voiceagent.setup_wizard import CATALOG, OmniRouteAdmin, getpass, connect  # noqa: E402


def main() -> int:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "providers.keys"
    if not src.exists():
        print(f"Create {src.name} with lines like  groq=your_key  (see this file's docstring).")
        return 1
    labels = {p.id: p.label for p in CATALOG}
    admin = OmniRouteAdmin(load_config().base_url)
    try:
        admin.login(getpass.getpass("OmniRoute dashboard password: ") if admin.login_required() else None)
    except Exception as exc:  # noqa: BLE001
        print(f"Could not sign in: {exc}")
        return 1
    good = bad = 0
    for line in src.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        pid, key = (s.strip() for s in line.split("=", 1))
        if not key or key.lower().startswith(("your", "paste")):
            continue
        ok, detail = connect(admin, pid, labels.get(pid, pid), key)
        print(f"{pid}: {'connected' if ok else 'failed (' + detail + ')'}")
        good, bad = good + ok, bad + (not ok)
    print(f"{good} connected, {bad} failed.")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
