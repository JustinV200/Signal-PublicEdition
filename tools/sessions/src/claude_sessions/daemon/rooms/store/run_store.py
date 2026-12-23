"""RunStore: one small JSON file per room run, so an id that ran can never start again.

Part of daemon/rooms/store. `<state>/room_runs/<run>.json` holds {"room", "state", "text", "error",
"at"}: owner-only, replaced atomically, the newest MAX_RECORDS kept (a working one is never
pruned). A file that can't be read still means its id is used: it reads as a failed run of no
room, so nobody gets its answer and nothing starts under it.
"""

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

from claude_sessions.daemon.rooms.run_spec import FAILED, WORKING

logger = logging.getLogger(__name__)

MAX_RECORDS = 2000
FOLDER_NAME = "room_runs"
SUFFIX = ".json"
UNREADABLE = {"room": "", "state": FAILED, "text": "", "error": "the record is unreadable", "at": 0}


class RunStore:
    """The run records under one state folder."""

    def __init__(self, state_dir: Path) -> None:
        """Use `<state_dir>/room_runs`; it is made on the first write."""
        self._folder = state_dir / FOLDER_NAME
        self._count: int | None = None  # Files in the folder, once looked at.

    def read(self, run: str) -> dict[str, Any] | None:
        """The run's record, or None when the id was never written."""
        try:
            data = json.loads(self._path(run).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as error:
            logger.warning("Can't read the record of run %s: %s", run, error)
            return dict(UNREADABLE)
        if not isinstance(data, dict) or not {"room", "state", "text", "error"} <= data.keys():
            return dict(UNREADABLE)
        return data

    def write(self, run: str, record: dict[str, Any]) -> None:
        """Replace the run's record, and drop the oldest finished ones past MAX_RECORDS.

        Raises:
            OSError: It couldn't be written.
        """
        path = self._path(run)
        is_new = not path.exists()
        self._folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        # Created owner-only; on Windows the state folder's own permissions apply.
        handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump({**record, "at": time.time()}, file)
        os.replace(temp, path)
        if is_new:
            self._count = len(self.ids()) if self._count is None else self._count + 1
            if self._count > MAX_RECORDS:
                self._prune()

    def ids(self) -> list[str]:
        """Every run id on record."""
        return [path.stem for path in self._folder.glob(f"*{SUFFIX}")]

    def _prune(self) -> None:
        """Delete the oldest records that aren't working, down to MAX_RECORDS."""
        paths = sorted(self._folder.glob(f"*{SUFFIX}"), key=lambda p: p.stat().st_mtime_ns)
        excess = len(paths) - MAX_RECORDS
        for path in paths:
            if excess <= 0:
                break
            record = self.read(path.stem)
            if record is not None and record["state"] != WORKING:
                path.unlink(missing_ok=True)
                excess -= 1
        self._count = MAX_RECORDS + excess

    def _path(self, run: str) -> Path:
        """The run's file (callers have checked the id's shape)."""
        return self._folder / f"{run}{SUFFIX}"
