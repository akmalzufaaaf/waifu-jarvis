"""First-run setup: connect free-tier providers to OmniRoute and write the API key to .env.

The user signs up at each provider themselves (we only open the page) and pastes the key.
Keys are sent straight to OmniRoute, which stores them encrypted. Nothing here creates accounts.

Flow: management password -> login -> for each chosen provider: add + test -> create an
OmniRoute API key -> save it to .env.
"""
from __future__ import annotations

import getpass
import re
import webbrowser
from dataclasses import dataclass

import httpx

from .config import ROOT


@dataclass(frozen=True)
class Provider:
    id: str          # OmniRoute provider id (verify against the dashboard if a add fails)
    label: str
    free: str        # short note on the free tier
    keys_url: str    # page where the user creates an API key


# Free tiers as listed in the OmniRoute README. Limits change; check the provider.
CATALOG = [
    Provider("groq", "Groq", "daily cap per model", "https://console.groq.com/keys"),
    Provider("gemini", "Google Gemini", "rate-limited free tier", "https://aistudio.google.com/apikey"),
    Provider("openrouter", "OpenRouter", ":free models, daily cap", "https://openrouter.ai/keys"),
    Provider("nvidia", "NVIDIA NIM", "about 40 requests/min", "https://build.nvidia.com/settings/api-keys"),
    Provider("cohere", "Cohere", "about 800K tokens/month", "https://dashboard.cohere.com/api-keys"),
    Provider("cerebras", "Cerebras", "free inference tier", "https://cloud.cerebras.ai/platform"),
    Provider("huggingface", "Hugging Face", "free inference credits", "https://huggingface.co/settings/tokens"),
    Provider("mistral", "Mistral", "free experiment tier", "https://console.mistral.ai/api-keys"),
    Provider("sambanova", "SambaNova", "free developer tier", "https://cloud.sambanova.ai/apis"),
    Provider("zai", "Z.AI GLM", "free GLM flash models", "https://z.ai/manage-apikey/apikey-list"),
    Provider("longcat", "LongCat", "free tier", "https://longcat.chat/platform/api_keys"),
]


class OmniRouteAdmin:
    """Thin client for OmniRoute's management API (session cookie from the dashboard password)."""

    def __init__(self, base_url: str) -> None:
        # base_url is the /v1 endpoint; management routes live at the server root.
        self.root = re.sub(r"/v1/?$", "", base_url.rstrip("/"))
        self.http = httpx.Client(base_url=self.root, timeout=30)

    def login(self, password: str | None) -> None:
        if password is None:
            return
        r = self.http.post("/api/auth/login", json={"password": password})
        if r.status_code == 401:
            raise RuntimeError("Wrong OmniRoute dashboard password.")
        if r.status_code == 403:
            raise RuntimeError("OmniRoute has no dashboard password yet. Set one in the dashboard first.")
        r.raise_for_status()
        if r.json().get("mfaRequired"):
            raise RuntimeError("OmniRoute has two-factor sign-in on. Finish setup in the dashboard instead.")

    def login_required(self) -> bool:
        try:
            return bool(self.http.get("/api/settings/require-login").json().get("requireLogin", True))
        except (httpx.HTTPError, ValueError):
            return True

    def add_provider(self, provider_id: str, name: str, api_key: str) -> str | None:
        r = self.http.post("/api/providers", json={"provider": provider_id, "name": name, "apiKey": api_key})
        r.raise_for_status()
        body = r.json()
        conn = body.get("connection", body) if isinstance(body, dict) else {}
        return conn.get("id")

    def test_provider(self, connection_id: str) -> tuple[bool, str]:
        r = self.http.post(f"/api/providers/{connection_id}/test")
        if r.status_code >= 400:
            return False, f"HTTP {r.status_code}"
        body = r.json() if r.content else {}
        ok = body.get("valid", body.get("success", body.get("ok", True)))
        return bool(ok), str(body.get("error", "") or "")

    def delete_provider(self, connection_id: str) -> None:
        self.http.delete(f"/api/providers/{connection_id}")

    def activate(self, connection_id: str) -> None:
        self.http.patch(f"/api/providers/{connection_id}", json={"isActive": True})

    def create_api_key(self, name: str) -> str:
        r = self.http.post("/api/keys", json={"name": name})
        r.raise_for_status()
        body = r.json()
        key = body.get("key") or body.get("apiKey") or (body.get("data") or {}).get("key")
        if not key:
            raise RuntimeError("OmniRoute created a key but the response had no secret. Copy one from the dashboard.")
        return key


def connect(admin: OmniRouteAdmin, provider_id: str, label: str, key: str) -> tuple[bool, str]:
    """Add a provider key, test it, activate it. A rejected key is removed again."""
    conn_id = None
    try:
        conn_id = admin.add_provider(provider_id, label, key)
        ok, detail = admin.test_provider(conn_id) if conn_id else (True, "")
        if ok and conn_id:
            admin.activate(conn_id)
    except httpx.HTTPError as exc:
        return False, str(exc)
    if not ok and conn_id:
        admin.delete_provider(conn_id)
    return ok, detail


# Tool-calling models, best first. The combo only includes ones whose provider is connected.
COMBO_NAME = "jarvis"
COMBO_CANDIDATES = [
    ("groq", "groq/openai/gpt-oss-120b"),
    ("cerebras", "cerebras/gpt-oss-120b"),
    ("groq", "groq/openai/gpt-oss-20b"),
    ("openrouter", "openrouter/auto"),
    ("kiro", "kr/claude-sonnet-5"),
]


def ensure_combo(admin: OmniRouteAdmin) -> bool:
    """Create the failover combo from connected providers (the auto/* combos skip some providers)."""
    conns = admin.http.get("/api/providers").json().get("connections", [])
    connected = {c["provider"] for c in conns if c.get("isActive")}
    models = [m for prov, m in COMBO_CANDIDATES if prov in connected]
    if not models:
        return False
    existing = admin.http.get("/api/combos").json().get("combos", [])
    if any(c.get("name") == COMBO_NAME for c in existing):
        return True
    r = admin.http.post("/api/combos", json={"name": COMBO_NAME, "strategy": "priority", "models": models})
    return r.status_code < 300


def set_env(name: str, value: str) -> None:
    """Set NAME=value in .env (created from .env.example if missing)."""
    env = ROOT / ".env"
    if not env.exists():
        example = ROOT / ".env.example"
        env.write_text(example.read_text(encoding="utf-8") if example.exists() else "", encoding="utf-8")
    lines = env.read_text(encoding="utf-8").splitlines()
    pattern = re.compile(rf"^\s*{re.escape(name)}\s*=")
    for i, line in enumerate(lines):
        if pattern.match(line):
            lines[i] = f"{name}={value}"
            break
    else:
        lines.append(f"{name}={value}")
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")


def needs_setup(api_key: str) -> bool:
    return api_key.strip() in {"", "changeme"}


def _choose() -> list[Provider]:
    print("\nFree-tier providers. Pick the ones you want (comma separated, or 'all'):")
    for i, p in enumerate(CATALOG, 1):
        print(f"  {i}. {p.label:<14} {p.free}")
    raw = input("> ").strip().lower()
    if raw in {"all", "a"}:
        return list(CATALOG)
    picked = []
    for part in re.split(r"[,\s]+", raw):
        if part.isdigit() and 1 <= int(part) <= len(CATALOG):
            picked.append(CATALOG[int(part) - 1])
    return picked


def run_setup(base_url: str) -> bool:
    print("waifu-jarvis first-time setup")
    print("You sign up at each provider yourself. This tool opens the page, takes the key you paste,")
    print("and adds it to OmniRoute. Free-tier terms and limits are set by each provider.\n")

    admin = OmniRouteAdmin(base_url)
    try:
        admin.login(getpass.getpass("OmniRoute dashboard password: ") if admin.login_required() else None)
    except (RuntimeError, httpx.HTTPError) as exc:
        print(f"Could not sign in to OmniRoute at {admin.root}: {exc}")
        return False

    added = 0
    for p in _choose():
        print(f"\n{p.label}: opening {p.keys_url}")
        webbrowser.open(p.keys_url)
        key = getpass.getpass(f"Paste your {p.label} API key (blank to skip): ").strip()
        if not key:
            continue
        ok, detail = connect(admin, p.id, p.label, key)
        if ok:
            added += 1
            print(f"  {p.label}: connected")
        else:
            print(f"  {p.label}: failed ({detail}). Not kept.")

    if not added:
        print("\nNo provider connected, so nothing was saved. Run `python main.py --setup` to try again.")
        return False

    try:
        api_key = admin.create_api_key("waifu-jarvis")
    except (RuntimeError, httpx.HTTPError) as exc:
        print(f"Could not create an OmniRoute API key: {exc}")
        return False
    set_env("OMNIROUTE_API_KEY", api_key)
    if ensure_combo(admin):
        for name in ("MODEL_SIMPLE", "MODEL_COMPLEX", "MODEL_CODING"):
            set_env(name, COMBO_NAME)
    print(f"\nDone. {added} provider(s) connected and OMNIROUTE_API_KEY saved to .env.")
    return True
