"""The room's Clears and which side of each one an item falls on (spec 7.5a).

Part of sync/rooms. A `clear` log entry starts the agent conversation over. An item belongs to
the stretch its author had reached when signing it: its signed `head`, never its `ts`, so every
replica holding the same log agrees.
"""

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass

from signal_rooms.content import LogView
from signal_rooms.sync.rooms.room import OpenRoom

CLEAR_OP = "clear"


@dataclass(frozen=True)
class ClearMark:
    """One placed `clear` entry: its hash, signer, the signer's log seq and time."""

    hash: str
    author: str
    seq: int
    ts: int


def clear_marks(room: OpenRoom) -> tuple[ClearMark, ...]:
    """The room's placed `clear` entries, in log order."""
    with room.lock:
        records = (room.log.get(entry_hash) for entry_hash in room.view.order)
        return tuple(
            ClearMark(r.hash, r.author, r.body["seq"], r.body["ts"])
            for r in records
            if r is not None and r.body["op"] == CLEAR_OP
        )


class Segments:
    """Which stretch between Clears an item belongs to."""

    def __init__(self, view: LogView, marks: Sequence[ClearMark]) -> None:
        """`view` and `marks` must come from the same replay (see `room_segments`)."""
        self._view = view
        self._count = len(marks)
        placed = (view.position(mark.hash) for mark in marks)
        self._positions = sorted(at for at in placed if at is not None)
        self._by_head: dict[str, int] = {}

    @property
    def current(self) -> int:
        """The number of the stretch after the last Clear."""
        return self._count

    def of(self, head: str) -> int:
        """The stretch of an item signed at log `head`: how many Clears its author had seen."""
        if head not in self._by_head:
            seen = self._view.seen_position(head)
            # The Clears placed no later than what the author had seen.
            self._by_head[head] = 0 if seen is None else bisect_right(self._positions, seen)
        return self._by_head[head]


def room_segments(room: OpenRoom) -> tuple[tuple[ClearMark, ...], Segments]:
    """The room's Clears and the Segments over them, read from one view under the room's lock."""
    with room.lock:
        marks = clear_marks(room)
        return marks, Segments(room.view, marks)
