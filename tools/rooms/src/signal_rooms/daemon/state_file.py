"""daemon.json: where the running rooms daemon listens and its two tokens, owner-only.

Modelled on tools/analysis-chamber's daemon/state_file.py (tools stay standalone). It is
replaced atomically, so a reader never sees it empty, through a temp file that is locked down
before the token goes in.
"""

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.owner_only import read_text, remove_file, write_json_atomic

logger = logging.getLogger(__name__)

STATE_FILE_NAME = "daemon.json"
# The only address the daemon binds and its clients dial.
LOOPBACK_HOST = "127.0.0.1"


@dataclass(frozen=True)
class DaemonState:
    """What a client needs to reach the daemon.

    Attributes:
        port: The loopback port.
        token: The CLI's bearer token.
        console_token: The console's bearer token (the only one signing routes accept).
        pid: The daemon's process id.
    """

    port: int
    token: str
    console_token: str
    pid: int


def write_state(state_dir: Path, state: DaemonState) -> Path:
    """Write daemon.json, owner-only.

    Raises:
        OSError: The file couldn't be written.
    """
    path = state_dir / STATE_FILE_NAME
    body = {
        "port": state.port,
        "token": state.token,
        "console_token": state.console_token,
        "pid": state.pid,
    }
    write_json_atomic(path, body)
    return path


def read_state(state_dir: Path) -> DaemonState | None:
    """The running daemon's state, or None if daemon.json is missing or malformed."""
    path = state_dir / STATE_FILE_NAME
    try:
        data = json.loads(read_text(path))
        return DaemonState(
            int(data["port"]), str(data["token"]), str(data["console_token"]), int(data["pid"])
        )
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.warning("can't read %s: %s", path, error)
        return None


def remove_state(state_dir: Path, token: str) -> None:
    """Delete daemon.json unless a newer daemon has since replaced it."""
    current = read_state(state_dir)
    if current is not None and current.token == token:
        remove_file(state_dir / STATE_FILE_NAME)
