"""The list of this install's rooms: `/rooms/list`, else the daemon's rooms.json (contract Q1).

rooms.json can be read while the daemon is dead, so a caller that needs the daemon must
also make a real call.
"""

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_jsonstate import read_bytes_retrying

from signal_console.rooms.daemon.client import RoomsClient
from signal_console.rooms.errors import RoomsError, no_room
from signal_console.rooms.ids import is_hex
from signal_console.rooms.log_once import LogOnce
from signal_console.rooms.shapes import iso

INDEX_FILE = "rooms.json"
INDEX_VERSION = 1
STATUSES = frozenset({"pending", "member", "removed", "ended"})
UNREADABLE_WORDS = "Couldn't read this PC's list of rooms."

log = logging.getLogger(__name__)
_list_trouble = LogOnce(log)  # the list is polled
_row_trouble = LogOnce(log)


@dataclass(frozen=True)
class RoomEntry:
    """One room this install knows.

    Attributes:
        id: 64 hex.
        name: The room's name (untrusted).
        folder: Its folder on this PC, or None.
        status: pending, member, removed or ended.
        last_activity: ISO time, or None when the source doesn't say.
    """

    id: str
    name: str
    folder: str | None
    status: str
    last_activity: str | None


@dataclass(frozen=True)
class RoomIndex:
    """This install's rooms; `is_whole` is False when a row made no sense and was left out."""

    entries: tuple[RoomEntry, ...] = ()
    is_whole: bool = True

    def find(self, room: str) -> RoomEntry | None:
        """The room with this id, or None when it may be among the rows left out.

        Raises:
            RoomsError: `no_room`.
        """
        entry = next((entry for entry in self.entries if entry.id == room), None)
        if entry is None and self.is_whole:
            raise no_room()
        return entry


async def room_index(client: RoomsClient, on_start: Callable[[], None] | None = None) -> RoomIndex:
    """Every room; direct messages and rows that make no sense are left out.

    Raises:
        RoomsError: The daemon can't be asked, or the list can't be read.
    """
    try:
        rows = (await client.read("/rooms/list", on_start=on_start)).get("rooms")
    except RoomsError as error:
        if error.code != "not_built":
            raise
        rows = await asyncio.to_thread(_file_rows, client.folder / INDEX_FILE)
    if not isinstance(rows, list):
        raise _unreadable("/rooms/list", "no list of rooms")
    _list_trouble.clear()
    # A direct message shares the list but isn't a room; dropped before the bad-row count.
    rows = [row for row in rows if not (isinstance(row, dict) and row.get("dm") is not None)]
    entries = tuple(entry for entry in map(_entry, rows) if entry is not None)
    if skipped := len(rows) - len(entries):
        _row_trouble.warn(f"skipped {skipped} bad rows in the list of rooms")
    else:
        _row_trouble.clear()
    return RoomIndex(entries, not skipped)


def _file_rows(path: Path) -> Any:
    """The rows of rooms.json: [] with no file, else a list (checked by the caller)."""
    try:
        data = json.loads(read_bytes_retrying(path))
    except FileNotFoundError:
        return []
    except (OSError, ValueError, RecursionError) as error:
        raise _unreadable(path.name, type(error).__name__) from None
    if not isinstance(data, dict) or type(data.get("v")) is not int or data["v"] != INDEX_VERSION:
        raise _unreadable(path.name, "not a version 1 list")
    rows = data.get("rooms")
    if not isinstance(rows, list):
        raise _unreadable(path.name, "no list of rooms")
    return rows


def _entry(row: Any) -> RoomEntry | None:
    status = row.get("status") if isinstance(row, dict) else None
    if not isinstance(status, str) or status not in STATUSES or not is_hex(row.get("id"), 64):
        return None
    name, folder = row.get("name"), row.get("folder", 0)  # null is "no folder", missing isn't
    if not isinstance(folder, str | None):
        return None
    return RoomEntry(
        row["id"],
        name if isinstance(name, str) else "",
        folder or None,
        status,
        None if row.get("last_activity") is None else iso(row["last_activity"]),
    )


def _unreadable(source: str, why: str) -> RoomsError:
    _list_trouble.warn(f"rooms list from {source}: {why}")
    return RoomsError(502, "daemon_error", UNREADABLE_WORDS)
