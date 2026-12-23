"""CLI helpers: JSON output and the errors a command reports as one plain line."""

import json
import sys
from typing import Any

from signal_rooms.daemon import DaemonClient, DaemonError, DaemonNotRunningError
from signal_rooms.hello import HelloError
from signal_rooms.identity import IdentityError, ProfileError
from signal_rooms.paths import state_dir
from signal_rooms.relays import RelayConfigError
from signal_rooms.secrets import SecretStoreError

JSON_INDENT = 2


class CommandError(Exception):
    """A feature command's plain refusal: shown as one line on stderr, exit 1."""


# Everything a command can fail with on purpose: shown as one line on stderr, exit 1.
USER_ERRORS = (
    CommandError,
    DaemonError,
    HelloError,
    IdentityError,
    ProfileError,
    RelayConfigError,
    SecretStoreError,
    OSError,
)


def print_json(value: Any) -> None:
    """Print `value` as indented JSON on stdout (the CLI's only output format)."""
    json.dump(value, sys.stdout, indent=JSON_INDENT)
    sys.stdout.write("\n")


def reload_if_running() -> dict:
    """Ask a running daemon to reload; returns `{"reloaded": bool}` for the command output."""
    try:
        DaemonClient(state_dir()).reload()
    except DaemonNotRunningError:
        return {"reloaded": False}
    return {"reloaded": True}
