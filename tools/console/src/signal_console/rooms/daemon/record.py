"""Where the rooms daemon is: its state folder and daemon.json."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from signal_console.paths import REPO_ROOT
from signal_console.state_files import read_json

STATE_DIR_ENV = "SIGNAL_ROOMS_STATE_DIR"
RECORD_FILE = "daemon.json"
MAX_PORT = 65535


@dataclass(frozen=True)
class DaemonRecord:
    """How to reach the running daemon. The token is left out of `repr` so it can't be logged."""

    port: int
    console_token: str = field(repr=False)
    pid: int


def rooms_state_dir() -> Path:
    """The daemon's state folder: $SIGNAL_ROOMS_STATE_DIR, else tools/rooms/.state."""
    override = os.environ.get(STATE_DIR_ENV)
    if override:
        return Path(override).expanduser().resolve()
    return REPO_ROOT / "tools" / "rooms" / ".state"


def read_record(folder: Path) -> DaemonRecord | None:
    """daemon.json in `folder`, or None if it's missing, unreadable or odd."""
    data = read_json(folder / RECORD_FILE) or {}
    port, token, pid = data.get("port"), data.get("console_token"), data.get("pid")
    # type() and not isinstance(): a JSON true is an int to Python.
    if type(port) is not int or not 1 <= port <= MAX_PORT or type(pid) is not int:
        return None
    # Printable ASCII without spaces, so it's safe inside a header.
    if not isinstance(token, str) or not token or not all("!" <= char <= "~" for char in token):
        return None
    return DaemonRecord(port, token, pid)
