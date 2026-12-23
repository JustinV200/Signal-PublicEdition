"""Where rooms keeps its state and finds the sidecar binary.

Every command and the daemon go through `state_dir()`, so one env var moves the whole install
(the tests and the two-install proof use that). Only a path ever goes in the env var.
"""

import os
import re
import sys
from pathlib import Path

STATE_DIR_ENV = "SIGNAL_ROOMS_STATE_DIR"
SIDECAR_ENV = "SIGNAL_ROOMS_SIDECAR"
ROOMS_HOME_ENV = "SIGNAL_ROOMS_HOME"
DEFAULT_ROOMS_HOME_NAME = "Signal Rooms"
ROOM_ID_PATTERN = re.compile(r"[0-9a-f]{64}")
TOOL_DIR = Path(__file__).resolve().parents[2]
# The real install's state folder. The test-signing gate is never on for this one.
DEFAULT_STATE_DIR = TOOL_DIR / ".state"
REPO_ROOT = TOOL_DIR.parents[1]
SIDECAR_NAME = "signal-iroh-sidecar" + (".exe" if sys.platform == "win32" else "")


def state_dir() -> Path:
    """The state folder: $SIGNAL_ROOMS_STATE_DIR (expanded, resolved) else tools/rooms/.state."""
    override = os.environ.get(STATE_DIR_ENV)
    if override:
        return Path(override).expanduser().resolve()
    return DEFAULT_STATE_DIR


def rooms_home() -> Path:
    """Where room folders live: $SIGNAL_ROOMS_HOME (expanded, resolved) else ~/Signal Rooms."""
    override = os.environ.get(ROOMS_HOME_ENV)
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / DEFAULT_ROOMS_HOME_NAME


def room_state_dir(state_dir: Path, room_id: str) -> Path:
    """The per-room state folder `<state_dir>/rooms/<room_id>`.

    Raises:
        ValueError: `room_id` isn't 64 lowercase hex characters (this blocks path traversal).
    """
    if not ROOM_ID_PATTERN.fullmatch(room_id):
        raise ValueError("a room id is 64 lowercase hex characters")
    return state_dir / "rooms" / room_id


def find_sidecar() -> Path | None:
    """The sidecar binary, or None: the env path, then tools/rooms/bin, then the cargo build."""
    override = os.environ.get(SIDECAR_ENV)
    if override and Path(override).is_file():
        return Path(override)
    candidates = (
        TOOL_DIR / "bin" / SIDECAR_NAME,
        TOOL_DIR / "sidecar" / "target" / "release" / SIDECAR_NAME,
    )
    return next((path for path in candidates if path.is_file()), None)
