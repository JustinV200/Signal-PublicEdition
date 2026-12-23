"""Reads the vault's `store.json` for the plaintext metadata the page shows, and nothing else.

Per login: `id`, `name`, `origins` (https hosts only) and `policy.confirm`. From the header only
`provider`. `username_hint`, `nonce`, `ciphertext`, `wrapped_dek`, `challenge` and
`unlock_params` are never read into a value, so none can reach the page, the activity log or
a log line. A file of an unexpected shape raises without chaining the original error.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from signal_console.server.tool_pages.desk._shared import iso_mtime
from signal_console.server.tool_pages.frame import ToolReadError, clean_text

# The vault's own id rule (tools/vault store schema).
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
MAX_NAME_CHARS = 100
PROVIDERS = ("hello", "passphrase")
NEVER = "never"
ALWAYS = "always"
VAULT_INIT_COMMAND = "uv run --project tools/vault --frozen --no-sync vault init"
MALFORMED_WORDS = "store.json is malformed (unexpected shape)"


@dataclass(frozen=True)
class LoginFacts:
    """One login's non-secret metadata."""

    id: str
    name: str
    origins: tuple[str, ...]
    confirm: str


@dataclass(frozen=True)
class StoreFacts:
    """What the page takes from `store.json`: the unlock method, the logins, the file's time."""

    provider: str | None
    records: tuple[LoginFacts, ...]
    modified: str | None


def no_vault_error() -> ToolReadError:
    """The error for a vault that was never created (the same words everywhere)."""
    return ToolReadError(
        "no vault yet: store.json is missing",
        "Create the vault in your own terminal, never through Claude.",
        VAULT_INIT_COMMAND,
    )


def host_of(url: str, schemes: tuple[str, ...] = ("https",)) -> str | None:
    """`host` or `host:port` of `url` when its scheme is in `schemes`, else None.

    Raises:
        ValueError: A port that isn't a number (callers treat the input as malformed).
    """
    parts = urlsplit(url)
    if parts.scheme.lower() not in schemes or not parts.hostname:
        return None
    return parts.hostname + (f":{parts.port}" if parts.port is not None else "")


def _login(item: dict) -> LoginFacts:
    """One record's allowlisted fields. Raises ValueError, KeyError or TypeError when malformed."""
    login_id = item["id"]
    if not isinstance(login_id, str) or not ID_PATTERN.fullmatch(login_id):
        raise ValueError("id")
    name = item["name"]
    if not isinstance(name, str):
        raise TypeError("name")
    hosts = (host_of(origin) for origin in item["origins"] if isinstance(origin, str))
    policy = item.get("policy")
    is_never = isinstance(policy, dict) and policy.get("confirm") == NEVER
    return LoginFacts(
        id=login_id,
        name=clean_text(name, MAX_NAME_CHARS),
        origins=tuple(host for host in hosts if host),
        confirm=NEVER if is_never else ALWAYS,
    )


def read_store(path: Path) -> StoreFacts:
    """The page's facts from `store.json`.

    Raises:
        ToolReadError: The file is missing (no vault yet), can't be read, or has an unexpected
            shape. The original error is dropped on purpose: it could carry a value.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise no_vault_error() from None
    except UnicodeDecodeError:
        raise ToolReadError(MALFORMED_WORDS) from None
    except OSError:
        raise ToolReadError("store.json couldn't be read") from None
    try:
        raw = json.loads(text)
        provider = raw.get("provider")
        records = tuple(_login(item) for item in raw["credentials"])
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ToolReadError(MALFORMED_WORDS) from None
    return StoreFacts(
        provider=provider if provider in PROVIDERS else None,
        records=records,
        modified=iso_mtime(path),
    )
