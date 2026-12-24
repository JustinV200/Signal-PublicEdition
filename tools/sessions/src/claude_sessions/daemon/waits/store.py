"""Wait and WaitStore: one agent wait and the registry file, `.state/waits.json` (spec 9).

The file is {"waits": [wait, ...], "forgotten": [wait, ...]}: the open ones, and those that are
over but whose scheduler item may still be there (deleting.py). It is written atomically (temp
file + replace) after every change, so a daemon restart or a reload keeps every open wait under
the same id. A file that can't be read is moved aside for inspection, as the agents file is.
"""

import json
import logging
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from claude_sessions.text import format_local_time

logger = logging.getLogger(__name__)

WAITS_FILE_NAME = "waits.json"
WAITS_KEY = "waits"
FORGOTTEN_KEY = "forgotten"
ENCODING = "utf-8"
TEMP_SUFFIX = ".tmp"
CORRUPT_SUFFIX = ".corrupt"


@dataclass(frozen=True)
class Wait:
    """One open wait: an agent waiting on something, backed by one scheduler item.

    Attributes:
        id: "w-" and 8 hex digits.
        agent_id: The agent the fired wait messages (its owner).
        what: What it waits for, in the agent's words.
        since: When it was made (seconds since the epoch).
        item_id: The scheduler item behind it.
        next_check: When its time trigger fires (epoch seconds); None for an event trigger
            (or when the scheduler couldn't say).
        kind: The trigger's kind, "time" or "event"; None in a wait saved before it was kept.
    """

    id: str
    agent_id: str
    what: str
    since: float
    item_id: str
    next_check: float | None = None
    kind: str | None = None

    def view(self) -> dict[str, Any]:
        """The wait as the tree and the ops show it, with local date-times."""
        return {
            "id": self.id,
            "agent": self.agent_id,
            "what": self.what,
            "since": format_local_time(self.since),
            "next_check": None if self.next_check is None else format_local_time(self.next_check),
            "next_check_at": self.next_check,  # Epoch seconds, for the tree's activity roll-up.
            "item_id": self.item_id,
        }


class WaitStore:
    """Loads and saves every open and forgotten wait as one JSON file."""

    def __init__(self, path: Path) -> None:
        """Args: path: the waits file (normally `<state dir>/waits.json`)."""
        self._path = path

    def load(self) -> tuple[list[Wait], list[Wait]]:
        """The saved (open, forgotten) waits; none when there is no file or it can't be read
        (then moved aside)."""
        try:
            raw = self._path.read_text(encoding=ENCODING)
        except FileNotFoundError:
            return [], []
        try:
            data = json.loads(raw)
            # A file from before forgotten waits were kept has none.
            entries = data[WAITS_KEY], data.get(FORGOTTEN_KEY, [])
            open_waits, forgotten = ([Wait(**entry) for entry in part] for part in entries)
            return open_waits, forgotten
        except (ValueError, TypeError, KeyError) as error:
            aside = self._path.with_name(f"{self._path.name}{CORRUPT_SUFFIX}-{int(time.time())}")
            logger.error("Can't read %s (%s); moved it to %s", self._path, error, aside)
            os.replace(self._path, aside)
            return [], []

    def save(self, waits: list[Wait], forgotten: list[Wait]) -> None:
        """Replace the file with these open and forgotten waits.

        Raises:
            OSError: The file couldn't be written.
        """
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self._path.with_name(self._path.name + TEMP_SUFFIX)
        # ASCII only: a lone surrogate in a wait's words would stop every later save.
        parts = {WAITS_KEY: waits, FORGOTTEN_KEY: forgotten}
        text = json.dumps(
            {key: [asdict(wait) for wait in part] for key, part in parts.items()},
            ensure_ascii=True,
        )
        temp_path.write_text(text, encoding=ENCODING)
        os.replace(temp_path, self._path)
