"""EventStore: the events table and the keys already handled. SQL only.

Part of events/store. A sequence number is never reused (AUTOINCREMENT), so a cursor stays
meaningful after old rows are trimmed.
"""

import sqlite3
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace

from signal_rooms.events.model import Event, Found, RoomRow, dump_data, is_own_removal
from signal_rooms.events.store.brief_queue import COLUMNS, BriefQueue, to_event
from signal_rooms.events.store.states import BRIEF_GAVE_UP, BRIEF_PENDING
from signal_rooms.events.store.trim import Limits, trim
from signal_rooms.events.store.withdraw import restore, withdraw_refused, withdrawn_keys

_DEFAULT_LIMITS = Limits()


@dataclass(frozen=True)
class Row:
    """A Found with what the feed decided about it: its unread thread and brief state."""

    found: Found
    thread: str
    brief: int


@dataclass(frozen=True)
class Query:
    """A page request. `since` is a sequence number, None for the newest page."""

    since: int | None
    limit: int
    room: str | None = None
    kinds: Sequence[str] = ()


@dataclass(frozen=True)
class Page:
    """Rows oldest first, the next sequence number to poll from, and what happened to `since`."""

    events: list[Event]
    cursor: int
    more: bool
    reset: bool


def _matching(query: Query) -> tuple[str, list]:
    """The query as SQL for a table with seq, room and kind: the condition and its arguments."""
    where, args = ["seq > ?"], [query.since or 0]
    if query.room is not None:
        where.append("room = ?")
        args.append(query.room)
    if query.kinds:
        where.append(f"kind IN ({', '.join('?' * len(query.kinds))})")
        args.extend(query.kinds)
    return " AND ".join(where), args


class EventStore(BriefQueue):
    """The events table of one open database."""

    def __init__(self, db: sqlite3.Connection, limits: Limits = _DEFAULT_LIMITS) -> None:
        super().__init__(db)
        self._limits = limits

    def feed_id(self) -> str:
        """The random id made with this database; cursors carry it."""
        with self._lock:
            return self._db.execute("SELECT value FROM meta WHERE name='feed'").fetchone()[0]

    def add(
        self,
        room: str,
        rows: Sequence[Row],
        now: int,
        silent: Collection[str] = (),
        baseline: RoomRow | None = None,
    ) -> int:
        """Store the rows whose key is new, then trim; returns how many events were added.

        The keys, their events and `baseline` (the room's row, on its first pass) go in one
        transaction. A key in `silent` is only marked seen, and a known key whose event was
        withdrawn gets it back.
        """
        added: Counter[str] = Counter()
        with self._lock, self._db:
            if baseline is not None:
                self._write_room(room, baseline)
            waiting = self._waiting(room)
            withdrawn = withdrawn_keys(self._db, room)
            for row in rows:
                key = row.found.key
                new = self._db.execute(
                    "INSERT OR IGNORE INTO seen VALUES (?, ?)", (room, key)
                ).rowcount
                if new and key not in silent:
                    self._insert(room, row, now, waiting)
                    added[row.found.kind] += 1
                elif key in withdrawn:
                    self._restore(withdrawn[key], row, waiting)
            if added and trim(self._db, room, set(added), self._limits):
                self._trimmed_text = True
        return added.total()

    def _waiting(self, room: str) -> Counter[str]:
        """How many of the room's events wait for the brief, by kind."""
        rows = self._db.execute(
            "SELECT kind, COUNT(*) FROM events WHERE brief=? AND room=? GROUP BY kind",
            (BRIEF_PENDING, room),
        )
        return Counter(dict(rows.fetchall()))

    def _queue_state(self, found: Found, waiting: Counter[str]) -> int:
        """The brief state for an event that wants to wait: given up when its kind's queue is
        full, because waiting rows are never trimmed (README)."""
        full = waiting[found.kind] >= self._limits.pending
        full = full and not is_own_removal(found.kind, found.data)
        return BRIEF_GAVE_UP if full else BRIEF_PENDING

    def _restore(self, seq: int, row: Row, waiting: Counter[str]) -> None:
        """Bring a withdrawn event back, within the same queue limit as a new one."""
        state = self._queue_state(row.found, waiting)
        if restore(self._db, seq, dump_data(row.found.data), row.thread, state):
            waiting[row.found.kind] += 1

    def _insert(self, room: str, row: Row, now: int, waiting: Counter[str]) -> None:
        """One new event."""
        found, brief = row.found, row.brief
        if brief == BRIEF_PENDING:
            brief = self._queue_state(found, waiting)
            waiting[found.kind] += brief == BRIEF_PENDING
        data = dump_data(found.data)
        self._db.execute(
            "INSERT INTO events(room, kind, who, ts, seen_at, data, thread, brief, key) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (room, found.kind, found.who, found.ts, now, data, row.thread, brief, found.key),
        )

    def withdraw(self, room: str, accepted: Collection[str]) -> None:
        """Blank the room's events made from items whose hash isn't in `accepted` (README)."""
        with self._lock, self._db:
            if withdraw_refused(self._db, room, accepted):
                self._unscrubbed = True
        self.scrub()

    def head(self) -> int:
        """The newest sequence number (0 when nothing was ever added)."""
        with self._lock:
            return self._head()

    def _head(self) -> int:
        row = self._db.execute("SELECT seq FROM sqlite_sequence WHERE name='events'").fetchone()
        return row[0] if row else 0

    def read(self, query: Query) -> Page:
        """One page, read with the head in one lock hold.

        A `since` past the head, or before a trimmed row that the query matches, is answered as
        if it were missing, with `reset` set.
        """
        with self._lock:
            head = self._head()
            since = query.since
            reset = since is not None and (since > head or self._trimmed_after(query))
            since = None if reset else since
            rows = self._rows(replace(query, since=since))
        more = len(rows) > query.limit
        rows = rows[: query.limit]
        if since is None:
            rows.reverse()  # newest were fetched first, so the row left out is an older one
        # A newest page ends at the head, whatever it left out.
        cursor = rows[-1][0] if more and since is not None else head
        return Page([to_event(row) for row in rows], cursor, more, reset)

    def _trimmed_after(self, query: Query) -> bool:
        """Whether a row the query matches was trimmed past its `since`."""
        where, args = _matching(query)
        sql = f"SELECT 1 FROM trimmed WHERE {where} LIMIT 1"
        return self._db.execute(sql, args).fetchone() is not None

    def _rows(self, query: Query) -> list[tuple]:
        """One row more than the limit, to know whether more match: oldest first after a
        `since`, newest first without one."""
        where, args = _matching(query)
        order = "DESC" if query.since is None else "ASC"
        sql = f"SELECT {COLUMNS} FROM events WHERE {where} ORDER BY seq {order} LIMIT ?"
        return self._db.execute(sql, [*args, query.limit + 1]).fetchall()

    def close(self) -> None:
        """Close the database."""
        with self._lock:
            self._db.close()
