"""Each room's saved places, in `<state>/rooms/<id>/chat_order.json`.

Part of chat/order/. The file holds only item hashes and numbers. A place is never dropped, or a
false line would jump to the bottom once its date passes. A file that can't be read or written
never stops a thread from being read: the places are kept in memory and tried again later.
"""

import json
import logging
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from signal_rooms.chat.order.rule import Line, Place, Spot, settle
from signal_rooms.checks import is_hex, is_int
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.paths import room_state_dir

log = logging.getLogger(__name__)
FILE_NAME = "chat_order.json"
VERSION = 1
RETRY_S = 30  # between tries at a stuck file: one try can block for 0.63 s under the lock


@dataclass
class _Room:
    """One room's places in memory. shortcut: about 110 bytes per placed line, rewritten whole;
    append instead past ~50k placed lines."""

    places: dict[str, Place] = field(default_factory=dict)
    loaded: bool = False  # the file was read, was missing, or was damaged
    dirty: bool = False  # something isn't saved yet
    retry_at: float = float("-inf")  # no file work before this (monotonic)
    stuck: bool = False  # already warned about the current streak of failures


def _parse(text: str) -> dict[str, Place]:
    """The places in the file's text.

    Raises:
        ValueError, KeyError, TypeError, RecursionError: It isn't a places file.
    """
    data = json.loads(text)
    if not isinstance(data, dict) or set(data) != {"v", "placed"}:
        raise ValueError("wrong keys")
    if not is_int(data["v"], VERSION, VERSION) or not isinstance(data["placed"], dict):
        raise ValueError("wrong version or shape")
    places = {}
    for item, pair in data["placed"].items():
        at, nth = pair
        if not (is_hex(item) and is_int(at) and is_int(nth)):
            raise ValueError("wrong entry")
        places[item] = Place(at, nth)
    return places


class RoomOrder:
    """Each room's saved places. Thread-safe; its lock is a leaf."""

    def __init__(
        self,
        state_dir: Path,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """`clock` is this PC's time (what lines are judged by); `monotonic` paces retries."""
        self._state_dir = state_dir
        self._clock = clock
        self._monotonic = monotonic
        self._rooms: dict[str, _Room] = {}
        # One lock over read, settle and save: several daemon threads read threads.
        self._lock = threading.Lock()

    def settle(self, room_id: str, lines: Sequence[Line]) -> dict[str, Spot]:
        """Every line's spot, saving any new place. Never raises for a file problem.

        Raises:
            ValueError: `room_id` isn't a room id.
        """
        path = room_state_dir(self._state_dir, room_id) / FILE_NAME
        with self._lock:
            room = self._rooms.setdefault(room_id, _Room())
            if not room.loaded and self._monotonic() >= room.retry_at:
                self._load(room, path)
            spots, changed = settle(lines, room.places, int(self._clock()))
            if changed:
                room.places.update(changed)
                room.dirty = True
            if room.loaded and room.dirty and self._monotonic() >= room.retry_at:
                self._save(room, path)
        return spots

    def _load(self, room: _Room, path: Path) -> None:
        """Merge the file into memory, the file's places winning."""
        try:
            saved = _parse(read_text(path))
        except FileNotFoundError:
            saved = {}
        except OSError as error:
            self._stuck(room, f"can't read {path}: {error}")
            return
        except (ValueError, KeyError, TypeError, RecursionError) as error:
            log.warning("chat: %s is damaged and will be replaced: %s", path, error)
            saved = {}
        room.dirty = bool(room.places.keys() - saved.keys())
        room.places.update(saved)
        room.loaded = True
        room.stuck = False

    def _save(self, room: _Room, path: Path) -> None:
        """Write the places; on failure keep them dirty and try again later."""
        data = {"v": VERSION, "placed": {h: list(p) for h, p in room.places.items()}}
        try:
            # Only hashes and numbers, and the owner-only path runs icacls on every write.
            write_json_atomic(path, data, owner_only=False)
        except OSError as error:
            self._stuck(room, f"can't write {path}: {error}")
            return
        room.dirty = False
        room.stuck = False

    def _stuck(self, room: _Room, message: str) -> None:
        """Put off the next try, warning once per streak of failures."""
        room.retry_at = self._monotonic() + RETRY_S
        if not room.stuck:
            room.stuck = True
            log.warning("chat: %s", message)
