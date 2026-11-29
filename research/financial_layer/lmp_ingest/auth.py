"""API-key loading and redaction.

Order: PJM_API_KEY environment variable, then a local .env file (repo root by default).
The key is only ever placed in the `Ocp-Apim-Subscription-Key` request header. It is never
printed, logged, written to manifests, debug dumps or exception messages.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from .errors import MissingAPIKeyError

ENV_VAR = "PJM_API_KEY"
HEADER = "Ocp-Apim-Subscription-Key"
_PLACEHOLDERS = {"", "your-key-here", "changeme", "<your-pjm-api-key>", "replace-me"}

# Every key value loaded in this process; used by redact() and the log filter.
_SECRETS: set[str] = set()


def _parse_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:]
        k, v = line.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        out[k.strip()] = v
    return out


def load_api_key(env_file: Path | None = None) -> str:
    """Return the key or raise MissingAPIKeyError (whose message never includes a value)."""
    key = os.environ.get(ENV_VAR, "").strip()
    source = f"environment variable {ENV_VAR}"
    if not key and env_file is not None and Path(env_file).is_file():
        key = _parse_env_file(Path(env_file)).get(ENV_VAR, "").strip()
        source = f"{Path(env_file).name} file"
    if key.lower() in _PLACEHOLDERS:
        raise MissingAPIKeyError(
            f"{ENV_VAR} is not configured on this machine. Set the environment variable or add "
            f"'{ENV_VAR}=...' to the git-ignored .env file at the repo root (see .env.example). "
            "A successful test in the PJM API portal does not configure the key locally.",
            env_file=str(env_file) if env_file else None,
        )
    register_secret(key)
    logging.getLogger("lmp_ingest").debug("API key loaded from %s", source)
    return key


def register_secret(value: str) -> None:
    if value:
        _SECRETS.add(value)


def redact(text: str) -> str:
    """Replace any loaded key value in `text`."""
    if not isinstance(text, str):
        text = str(text)
    for s in _SECRETS:
        if s:
            text = text.replace(s, "***REDACTED***")
    return text


def sanitize_headers(headers: dict) -> dict:
    """Headers safe to persist: the subscription header is dropped entirely."""
    return {k: v for k, v in dict(headers).items() if k.lower() != HEADER.lower()}


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if _SECRETS:
            record.msg = redact(record.getMessage())
            record.args = ()
        return True
