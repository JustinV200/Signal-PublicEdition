"""SQL for the events waiting for the brief and the record of what was put there.

Part of events/store. The record (`briefed`) is its own table, so trimming the feed can't reset
the hourly cap.
"""

import json
from collections.abc import Sequence

from signal_rooms.events.model import Event
from signal_rooms.events.store.marks import MarkStore
from signal_rooms.events.store.states import BRIEF_DONE, BRIEF_PENDING

COLUMNS = "seq, room, kind, who, ts, seen_at, data"
_KEEP_S = 2 * 3600  # twice the cap's window, for events that waited in the queue


def to_event(row: tuple) -> Event:
    """An Event from a row of COLUMNS."""
    return Event(*row[:6], json.loads(row[6]))


class BriefQueue(MarkStore):
    """The brief side of the events table."""

    def pending_brief(self, limit: int) -> list[Event]:
        """The oldest events still waiting to be put in the brief."""
        with self._lock:
            rows = self._db.execute(
                f"SELECT {COLUMNS} FROM events WHERE brief=? ORDER BY seq LIMIT ?",
                (BRIEF_PENDING, limit),
            ).fetchall()
        return [to_event(row) for row in rows]

    def is_pending(self, event: Event) -> bool:
        """Whether the event still waits (its item may have been refused since it was read)."""
        with self._lock:
            row = self._db.execute("SELECT brief FROM events WHERE seq=?", (event.seq,)).fetchone()
        return row is not None and row[0] == BRIEF_PENDING

    def brief_result(self, event: Event, state: int) -> None:
        """Record what became of one event's brief entry (a BRIEF_* state)."""
        with self._lock, self._db:
            self._db.execute("UPDATE events SET brief=? WHERE seq=?", (state, event.seq))
            if state == BRIEF_DONE:
                row = (event.room, event.kind, event.seen_at)
                self._db.execute("INSERT INTO briefed VALUES (?, ?, ?)", row)
                self._db.execute("DELETE FROM briefed WHERE seen_at<?", (event.seen_at - _KEEP_S,))

    def brief_count(self, event: Event, kinds: Sequence[str], window_s: int) -> int:
        """How many `kinds` events of the event's room, seen in the `window_s` up to when it was,
        made it to the brief. Later ones don't count: the PC clock may have been set back since."""
        marks = ", ".join("?" * len(kinds))
        sql = (
            "SELECT COUNT(*) FROM briefed "
            f"WHERE room=? AND seen_at>? AND seen_at<=? AND kind IN ({marks})"
        )
        args = (event.room, event.seen_at - window_s, event.seen_at, *kinds)
        with self._lock:
            return self._db.execute(sql, args).fetchone()[0]
