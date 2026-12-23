"""The daemon's heartbeat file: the daemon writes it every loop, status reads it."""

import os
from datetime import datetime

from signal_jsonstate import read_json_object, write_json_atomic

from rcs_tool.config import StatePaths

# A beat older than this many poll intervals (and at least the floor) means no daemon.
STALE_INTERVALS = 3
STALE_FLOOR_S = 60.0


def write_heartbeat(paths: StatePaths, now: datetime) -> None:
    """Record that the daemon is alive now. Raises StateFileError if it can't be written."""
    write_json_atomic(paths.heartbeat, {"pid": os.getpid(), "beat_at": now.isoformat()})


def daemon_running(paths: StatePaths, now: datetime, poll_interval_s: float) -> bool:
    """Whether a daemon has beaten recently.

    Args:
        paths: The state files.
        now: Aware current time.
        poll_interval_s: The daemon's loop interval from rcs.toml.

    Returns:
        True if the last beat is fresh; False if it's stale, missing or unreadable.
    """
    beat = read_json_object(paths.heartbeat).get("beat_at")
    try:
        beat_at = datetime.fromisoformat(beat) if isinstance(beat, str) else None
    except ValueError:
        return False
    if beat_at is None or beat_at.tzinfo is None:
        return False
    stale_after_s = max(STALE_FLOOR_S, STALE_INTERVALS * poll_interval_s)
    return (now - beat_at).total_seconds() <= stale_after_s
