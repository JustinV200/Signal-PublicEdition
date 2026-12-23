"""The two files presence keeps in the state folder: the off switches and the last-seen times.

Part of presence/. `presence_settings.json` holds the typing and receipts switches;
`presence.json` holds when each member node was last seen. Nothing else is ever written.
"""

import json
import logging
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.checks import is_int
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.presence.tracker import PresenceTracker

log = logging.getLogger(__name__)

SETTINGS_FILE_NAME = "presence_settings.json"
SEEN_FILE_NAME = "presence.json"
VERSION = 1
SAVE_EVERY_S = 300.0


@dataclass(frozen=True)
class PresenceSettings:
    """Whether we send typing, and whether we send and see read receipts."""

    typing: bool = True
    receipts: bool = True


def load_settings(state_dir: Path) -> PresenceSettings:
    """The stored switches. No file: both on. A damaged file: both off, with a warning, since
    we must never send what someone may have turned off."""
    path = state_dir / SETTINGS_FILE_NAME
    try:
        data = json.loads(read_text(path))
        if set(data) != {"v", "typing", "receipts"} or data["v"] != VERSION:
            raise ValueError("wrong shape")
        if not all(isinstance(data[k], bool) for k in ("typing", "receipts")):
            raise ValueError("not true or false")
    except FileNotFoundError:
        return PresenceSettings()
    except (OSError, ValueError, TypeError) as error:
        log.warning("presence: %s is unreadable, typing and receipts are off: %s", path, error)
        return PresenceSettings(typing=False, receipts=False)
    return PresenceSettings(data["typing"], data["receipts"])


def save_settings(state_dir: Path, settings: PresenceSettings) -> None:
    """Write the switches.

    Raises:
        OSError: the file couldn't be written.
    """
    data = {"v": VERSION, "typing": settings.typing, "receipts": settings.receipts}
    write_json_atomic(state_dir / SETTINGS_FILE_NAME, data)


class SeenFile:
    """`presence.json`: read once into the tracker, rewritten every SAVE_EVERY_S if changed."""

    def __init__(
        self, state_dir: Path, tracker: PresenceTracker, clock: Callable[[], float]
    ) -> None:
        self._path = state_dir / SEEN_FILE_NAME
        self._tracker, self._clock = tracker, clock
        self._saved = _load_seen(self._path)
        tracker.load(self._saved)
        self._next = clock() + SAVE_EVERY_S

    def is_due(self) -> bool:
        """Whether it is time to look at saving again."""
        return self._clock() >= self._next

    def save(self, nodes: Collection[str]) -> None:
        """Store the last-seen times of `nodes` (the current members), if they changed."""
        self._next = self._clock() + SAVE_EVERY_S
        if not nodes:  # rooms not loaded: don't wipe the file
            return
        seen = self._tracker.snapshot(nodes)
        if seen == self._saved:
            return
        try:
            write_json_atomic(self._path, {"v": VERSION, "seen": seen})
            self._saved = seen
        except OSError as error:
            log.warning("presence: can't save the last-seen times: %s", error)


def _load_seen(path: Path) -> dict[str, int]:
    """Node -> unix time last seen; {} when the file is missing or damaged."""
    try:
        data = json.loads(read_text(path))
        seen = data["seen"]
        if data["v"] != VERSION or not all(is_int(when) for when in seen.values()):
            raise ValueError("wrong shape")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        log.warning("presence: %s is unreadable, ignoring it: %s", path, error)
        return {}
    return seen
