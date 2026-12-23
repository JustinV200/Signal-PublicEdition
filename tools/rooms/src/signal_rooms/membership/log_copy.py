"""A copy of a room's log, to replay outside the room's lock.

Part of membership. A preview may take several replays of the whole log, and every room's inbox
waits while one room's lock is held; a copy takes a moment. Signing keeps the lock instead, so what
it checked is what it appends to.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from signal_rooms.content import LogView
from signal_rooms.signing import SignedRecord
from signal_rooms.sync import OpenRoom


@dataclass(frozen=True)
class _Records:
    """Reads like the room's log store."""

    by_hash: Mapping[str, SignedRecord]

    def hashes(self) -> Iterable[str]:
        return self.by_hash.keys()

    def get(self, entry_hash: str) -> SignedRecord | None:
        return self.by_hash.get(entry_hash)


@dataclass(frozen=True)
class LogCopy:
    """A room's stored entries and replayed view at one moment; neither changes later."""

    log: _Records
    view: LogView


type LoggedRoom = OpenRoom | LogCopy  # what planning an entry reads


def copy_log(room: OpenRoom) -> LogCopy:
    """The room's log as it is now; the caller holds `room.lock`."""
    records = {h: r for h in room.log.hashes() if (r := room.log.get(h)) is not None}
    return LogCopy(_Records(records), room.view)
