"""The phone door's config, .state/remote.json: the tailnet host, the owner's login, the ports.

The file exists only after the owner runs `console phone enable` in their own
terminal; without it (or with one that doesn't pass these checks) the phone
door stays shut. No server imports, so the doctor and the CLI can read it.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_console.paths import DEFAULT_PORT, PHONE_LISTEN_PORT, PHONE_PUBLIC_PORT
from signal_console.state_files import write_json

# A MagicDNS name: <machine>.<tailnet>.ts.net, lower case. Anything else is refused,
# so the door can never be pointed at a public name by a typo.
_TAILNET_HOST = re.compile(r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9-]+)+\.ts\.net$")
# A Tailscale login (`name@example.com`, `name@github`): no spaces or control characters.
_LOGIN = re.compile(r"^[!-~]{1,254}$")
# How `tailscale status` cuts a long login short (`alex@`); such a login never
# matches Serve's header.
_CUT_SHORT_ENDINGS = ("@", "...")
# Listen ports below this need admin rights on some systems; the door never wants one.
MIN_LISTEN_PORT = 1024
MAX_PORT = 65535


class RemoteConfigError(ValueError):
    """remote.json, or a value for it, isn't valid."""


@dataclass(frozen=True)
class RemoteConfig:
    """Where the phone door listens and who may use it.

    Attributes:
        host: The PC's MagicDNS name, e.g. `pc.tail1234.ts.net`.
        login: The owner's Tailscale login; Serve's identity header must equal it.
        public_port: The HTTPS port `tailscale serve` publishes (8443).
        listen_port: The 127.0.0.1 port the door binds (8791).
    """

    host: str
    login: str
    public_port: int = PHONE_PUBLIC_PORT
    listen_port: int = PHONE_LISTEN_PORT

    @property
    def origin(self) -> str:
        """The page's origin as the phone's browser sends it."""
        return f"https://{self.host}:{self.public_port}"

    @property
    def allowed_hosts(self) -> frozenset[str]:
        """The Host header values the door accepts: the name with or without its port."""
        return frozenset({self.host, f"{self.host}:{self.public_port}"})

    def link(self, fragment: str) -> str:
        """The page's address with `fragment` after `#` (a pairing or login key)."""
        return f"{self.origin}/#{fragment}"

    def as_json(self) -> dict[str, Any]:
        """The object remote.json holds."""
        return {
            "host": self.host,
            "login": self.login,
            "publicPort": self.public_port,
            "listenPort": self.listen_port,
        }


def parse_remote_config(payload: Any) -> RemoteConfig:
    """Check a remote.json object (or values typed into `console phone enable`).

    Raises:
        RemoteConfigError: A field is missing, of the wrong type, or out of range.
    """
    if not isinstance(payload, dict):
        raise RemoteConfigError("remote.json must hold a JSON object")
    host, login = payload.get("host"), payload.get("login")
    if not isinstance(host, str) or not _TAILNET_HOST.match(host):
        raise RemoteConfigError("host must be the PC's Tailscale name, like pc.tail1234.ts.net")
    if not isinstance(login, str) or not _LOGIN.match(login):
        raise RemoteConfigError("login must be your Tailscale login, like you@example.com")
    if login.endswith(_CUT_SHORT_ENDINGS):
        raise RemoteConfigError(
            f"login {login!r} looks cut short; copy the whole login from"
            " the Tailscale admin console's Users page"
        )
    public_port = _port(payload.get("publicPort", PHONE_PUBLIC_PORT), "publicPort", 1)
    listen_port = _port(payload.get("listenPort", PHONE_LISTEN_PORT), "listenPort", MIN_LISTEN_PORT)
    if listen_port == DEFAULT_PORT:
        raise RemoteConfigError(f"listenPort can't be the console's own port {DEFAULT_PORT}")
    return RemoteConfig(host, login, public_port, listen_port)


def load_remote_config(path: Path) -> RemoteConfig | None:
    """The config in `path`, or None when there's no file (the door is off).

    Raises:
        RemoteConfigError: The file exists but can't be read or isn't valid.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as error:
        raise RemoteConfigError(f"remote.json can't be read ({type(error).__name__})") from error
    try:
        payload = json.loads(text)
    except (ValueError, RecursionError) as error:
        raise RemoteConfigError("remote.json isn't JSON") from error
    return parse_remote_config(payload)


def save_remote_config(path: Path, config: RemoteConfig) -> None:
    """Write remote.json (owner-only, like the rest of .state).

    Raises:
        OSError: It couldn't be locked or written.
    """
    write_json(path, config.as_json(), is_private=True)


def _port(value: Any, name: str, lowest: int) -> int:
    # bool is an int subclass, and True isn't a port.
    if isinstance(value, bool) or not isinstance(value, int) or not lowest <= value <= MAX_PORT:
        raise RemoteConfigError(f"{name} must be a port number from {lowest} to {MAX_PORT}")
    return value
