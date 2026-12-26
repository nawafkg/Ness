import json
import os
from pathlib import Path
import urllib.error
import urllib.request

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


# Load KEY=VALUE pairs from `.env` into os.environ (existing shell env vars take priority).
def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


_load_dotenv(ENV_FILE)

URL = os.environ.get("NESS_API_URL", "http://127.0.0.1:8080/v1/chat/completions")
API_KEY = os.environ.get("NESS_API_KEY", "")
MODEL = os.environ.get("NESS_MODEL", "")


# Raised when a remote API returns an HTTP error (401, 404, 429, 500, etc.).
class APIError(Exception):
    pass


# Send messages (and optional tool definitions) to the configured model over HTTP.
def ask(messages: list[dict], tools: list[dict] | None = None) -> tuple[dict, dict]:
    payload: dict = {"messages": messages}
    if MODEL:
        payload["model"] = MODEL
    if tools:
        payload["tools"] = tools

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "ness-harness/0.1",
    }
    if API_KEY:
        headers["Authorization"] = f"Bearer {API_KEY}"

    request = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace").strip()
        raise APIError(f"HTTP {err.code}: {body[:240]}") from err

    return data["choices"][0]["message"], data.get("usage", {})
