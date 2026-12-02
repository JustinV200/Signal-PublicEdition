"""The update state file, .state/update.json: the last check, the undo point and the run lock.

Shape (spec 9): {state, behind, ahead, dirty, conflicts, checked_at, message,
pre_update_sha, local_commit_sha, post_update_sha, running, last_result}.
`post_update_sha` is HEAD as the update left it: undo is offered only while HEAD
is still there, so commits made since are never dropped. `running` is the pid of
the process running an update or undo, so a crashed run never locks updates
forever. Written atomically (temp file, then rename), so a reader never sees half a file.
"""

import json
import os
from pathlib import Path
from typing import Any

import psutil

from signal_console.state_files import ensure_state_dir, read_json

UPDATE_FILE = "update.json"

UP_TO_DATE = "up_to_date"
AVAILABLE = "available"
NEEDS_CLAUDE = "needs_claude"
BLOCKED = "blocked"
ERROR = "error"
UNKNOWN = "unknown"

EMPTY_STATE: dict[str, Any] = {
    "state": UNKNOWN,
    "behind": 0,
    "ahead": 0,
    "dirty": False,
    "conflicts": [],
    "checked_at": None,
    "message": "Not checked yet.",
    "pre_update_sha": None,
    "local_commit_sha": None,
    "post_update_sha": None,
    "running": None,
    "last_result": None,
}


def load_state(path: Path) -> dict[str, Any]:
    """The saved state over EMPTY_STATE's defaults (a missing or broken file reads as empty)."""
    saved = read_json(path) or {}
    return {**EMPTY_STATE, **{key: saved[key] for key in EMPTY_STATE if key in saved}}


def save_state(path: Path, state: dict[str, Any]) -> None:
    """Write the state atomically.

    Raises:
        OSError: The folder or file couldn't be written.
    """
    ensure_state_dir(path.parent)
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(temp_path, path)


def update_state(path: Path, **changes: Any) -> dict[str, Any]:
    """Load, apply `changes`, save, and return the new state."""
    state = {**load_state(path), **changes}
    save_state(path, state)
    return state


def is_running(state: dict[str, Any]) -> bool:
    """True when the recorded update/undo process is still alive."""
    pid = state.get("running")
    return isinstance(pid, int) and psutil.pid_exists(pid)
