"""The relay list: which iroh relays this install uses (relays.json).

Rules match the sidecar's /v1/start validation (the contract, README section "Contract"):
`public` takes no urls, `custom` and `public_then_custom` take 1..8 https urls. The sidecar
can't order "public then custom" (iroh picks the home relay by latency), so it uses the union.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from signal_rooms.owner_only import read_text, write_json_atomic

RELAYS_FILE = "relays.json"
RELAYS_VERSION = 1
MODES = ("public", "custom", "public_then_custom")
MAX_URLS = 8
MAX_URL_CHARS = 256


class RelayConfigError(ValueError):
    """The relay mode or a url is invalid, or relays.json is malformed."""


@dataclass(frozen=True)
class RelayConfig:
    """A validated relay list. The default is n0's public relays."""

    mode: str = "public"
    urls: tuple[str, ...] = ()

    def to_json(self) -> dict:
        """The `relays` object of the sidecar's /v1/start body."""
        return {"mode": self.mode, "urls": list(self.urls)}


def validate_relays(mode: object, urls: object) -> RelayConfig:
    """Check a mode and its urls and return the config.

    Raises:
        RelayConfigError: Unknown mode, wrong url count for the mode, or a bad url (not https,
            over 256 characters, no host, or userinfo in it).
    """
    if mode not in MODES:
        raise RelayConfigError(f"relay mode must be one of {', '.join(MODES)}.")
    if not isinstance(urls, list | tuple) or not all(isinstance(url, str) for url in urls):
        raise RelayConfigError("relay urls must be a list of text.")
    if mode == "public" and urls:
        raise RelayConfigError("the public mode takes no urls.")
    if mode != "public" and not 1 <= len(urls) <= MAX_URLS:
        raise RelayConfigError(f"the {mode} mode needs 1 to {MAX_URLS} urls.")
    for url in urls:
        check_relay_url(url)
    return RelayConfig(mode, tuple(urls))


def check_relay_url(url: str) -> None:
    """Raise RelayConfigError unless `url` is a usable relay url (also used for a hello's hint)."""
    if len(url) > MAX_URL_CHARS or not url.startswith("https://"):
        raise RelayConfigError(f"relay url must be https and at most {MAX_URL_CHARS} characters.")
    try:
        parts = urlparse(url)
        has_userinfo = (
            parts.username is not None or parts.password is not None or "@" in parts.netloc
        )
        host = parts.hostname
    except ValueError:
        raise RelayConfigError("relay url isn't a valid address.") from None
    if not host or has_userinfo:
        raise RelayConfigError("relay url needs a host and no user name or password.")


def load_relays(state_dir: Path) -> RelayConfig:
    """Read relays.json; a missing file is the default (public).

    Raises:
        RelayConfigError: The file is unreadable or invalid.
    """
    path = state_dir / RELAYS_FILE
    try:
        data = json.loads(read_text(path))
    except FileNotFoundError:
        return RelayConfig()
    except (OSError, ValueError) as error:
        raise RelayConfigError(f"Can't read {path}: {error}") from None
    if not isinstance(data, dict) or data.get("v") != RELAYS_VERSION:
        raise RelayConfigError(f"{path} isn't a version {RELAYS_VERSION} relay file.")
    return validate_relays(data.get("mode"), data.get("urls"))


def save_relays(state_dir: Path, config: RelayConfig) -> None:
    """Validate and write relays.json.

    Raises:
        RelayConfigError: The config is invalid.
        OSError: The file couldn't be written.
    """
    checked = validate_relays(config.mode, list(config.urls))
    write_json_atomic(
        state_dir / RELAYS_FILE, {"v": RELAYS_VERSION, **checked.to_json()}, owner_only=False
    )
