"""SQL for what the feed remembers about rooms: read marks, baselines and active conflicts.

Part of events/store. Each method is one transaction under the shared lock.
"""

import json
import sqlite3
import threading
import time
from collections.abc import Mapping, Sequence

from signal_rooms.events.model import RoomRow
from signal_rooms.events.store.withdraw import remove_room_text

_TRIM_SCRUB_EVERY_S = 600  # a full group trims on every add
_ROOM_ROW = "INSERT OR REPLACE INTO rooms VALUES (?, ?, ?, ?, ?)"


class MarkStore:
    """The base of EventStore: the connection, its lock and the per-room tables."""

    def __init__(self, db: sqlite3.Connection) -> None:
        self._db = db
        self._lock = threading.Lock()
        self._unscrubbed = True  # a crash may have left removed text in the WAL
        self._trimmed_text = False  # less urgent than withdrawn text
        self._scrubbed_at = float("-inf")  # monotonic

    def scrub(self) -> None:
        """Empty the WAL if text was removed since it last was; for trimmed rows alone, at most
        every _TRIM_SCRUB_EVERY_S. A busy or locked database leaves it for the next call."""
        with self._lock:
            due = time.monotonic() - self._scrubbed_at >= _TRIM_SCRUB_EVERY_S
            if not (self._unscrubbed or (self._trimmed_text and due)):
                return
            (wait_ms,) = self._db.execute("PRAGMA busy_timeout").fetchone()
            self._db.execute("PRAGMA busy_timeout=0")  # don't hold the lock waiting
            try:
                busy = self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
            except sqlite3.OperationalError:
                return
            finally:
                self._db.execute(f"PRAGMA busy_timeout={wait_ms}")
            if not busy:
                self._unscrubbed = self._trimmed_text = False
                self._scrubbed_at = time.monotonic()

    def room_facts(self, room: str) -> RoomRow | None:
        """The room's baseline row, or None before its first pass."""
        with self._lock:
            row = self._db.execute(
                "SELECT since, mode, owner, ended FROM rooms WHERE room=?", (room,)
            ).fetchone()
        return None if row is None else RoomRow(row[0], row[1], row[2], bool(row[3]))

    def set_room_facts(self, room: str, facts: RoomRow) -> None:
        """Store or replace the room's row."""
        with self._lock, self._db:
            self._write_room(room, facts)

    def _write_room(self, room: str, facts: RoomRow) -> None:
        """The room's row, inside the caller's transaction."""
        row = (room, facts.since, facts.mode, facts.owner, int(facts.ended))
        self._db.execute(_ROOM_ROW, row)

    def followed_rooms(self) -> list[str]:
        """The rooms that have a baseline."""
        with self._lock:
            return [room for (room,) in self._db.execute("SELECT room FROM rooms")]

    def forget_room(self, room: str) -> None:
        """For a room that is no longer ours: drop its baseline and conflicts, so following it
        again starts afresh, and remove its events' member text (README)."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM rooms WHERE room=?", (room,))
            self._db.execute("DELETE FROM conflicts WHERE room=?", (room,))
            remove_room_text(self._db, room)
            self._unscrubbed = True
        self.scrub()

    def active_conflicts(self, room: str) -> dict[tuple[str, str], tuple[str, ...]]:
        """(repo, other fingerprint or 'main') -> the conflicted paths already reported."""
        with self._lock:
            rows = self._db.execute(
                "SELECT repo, other, shared FROM conflicts WHERE room=?", (room,)
            ).fetchall()
        return {(repo, other): tuple(json.loads(shared)) for repo, other, shared in rows}

    def set_conflicts(self, room: str, repo: str, rows: Mapping[str, Sequence[str]]) -> None:
        """Replace the repo's active conflicts with `rows` (other -> paths)."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM conflicts WHERE room=? AND repo=?", (room, repo))
            self._db.executemany(
                "INSERT INTO conflicts VALUES (?, ?, ?, ?)",
                [(room, repo, other, json.dumps(list(paths))) for other, paths in rows.items()],
            )

    def unread_rows(self) -> list[tuple[str, str, str, int]]:
        """(room, kind, thread, count) of the events past each thread's read mark."""
        with self._lock:
            return self._db.execute(
                "SELECT e.room, e.kind, e.thread, COUNT(*) FROM events e "
                "LEFT JOIN marks m ON m.room=e.room AND m.thread=e.thread "
                "WHERE e.thread != '' AND e.seq > COALESCE(m.seq, 0) "
                "GROUP BY e.room, e.kind, e.thread"
            ).fetchall()

    def mark_read(self, room: str, thread: str, seq: int) -> None:
        """Move the thread's read mark forward to `seq` (never back)."""
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO marks VALUES (?, ?, ?) "
                "ON CONFLICT(room, thread) DO UPDATE SET seq=MAX(seq, excluded.seq)",
                (room, thread, seq),
            )
