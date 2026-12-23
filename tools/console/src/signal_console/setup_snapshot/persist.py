"""Load and save the snapshot file (`setup-snapshot.json` in the console's .state folder)."""

import json
import logging
from pathlib import Path

from signal_console.setup_snapshot.model import StatusSnapshot, from_json, to_json
from signal_console.state_files import read_json

SNAPSHOT_FILE = "setup-snapshot.json"

log = logging.getLogger(__name__)


def load_snapshot(path: Path) -> StatusSnapshot | None:
    """The saved snapshot, or None when the file is missing or isn't a snapshot."""
    raw = read_json(path)
    return from_json(raw) if raw is not None else None


def save_snapshot(path: Path, snapshot: StatusSnapshot) -> None:
    """Save the snapshot. A failed save is logged, not raised: it only costs a slower next start.

    Written directly rather than with `state_files.write_json`: that re-locks the folder
    (an icacls run on Windows) and this runs on the event loop after every refresh. The
    folder was locked when the console started and the snapshot holds no secret.
    """
    try:
        path.write_text(json.dumps(to_json(snapshot)), encoding="utf-8")
    except OSError:
        log.warning("couldn't save %s", path, exc_info=True)
