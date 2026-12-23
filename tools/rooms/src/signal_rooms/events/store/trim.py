"""Keeping the events table small without one flood pushing out other news.

Part of events/store. The rules this must keep are in README.md ("Trimming: what always holds").
Every function runs inside the caller's transaction.
"""

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

from signal_rooms.events.model import BULK_KINDS
from signal_rooms.events.store.states import BRIEF_PENDING

MAX_EVENTS = 20_000
MAX_PER_GROUP = 5_000
MAX_PENDING = 50


@dataclass(frozen=True)
class Limits:
    """`events`: bulk rows in all rooms; `group`: rows per kind and room; `pending`: how many of
    a group may wait for the brief (keep it above the sender's hourly caps)."""

    events: int = MAX_EVENTS
    group: int = MAX_PER_GROUP
    pending: int = MAX_PENDING


def trim(db: sqlite3.Connection, room: str, kinds: set[str], limits: Limits) -> bool:
    """Trim the `kinds` just added to `room`, then share the total out between all bulk groups.
    Returns whether any row was removed."""
    removed = [_keep_newest(db, room, kind, limits.group) for kind in kinds]
    marks = ", ".join("?" * len(BULK_KINDS))
    groups = db.execute(
        f"SELECT room, kind, COUNT(*) FROM events WHERE kind IN ({marks}) GROUP BY room, kind",
        tuple(BULK_KINDS),
    ).fetchall()
    share = _share([size for *_, size in groups], limits.events)
    for group_room, kind, size in groups:
        if share is not None and size > share:
            removed.append(_keep_newest(db, group_room, kind, share))
    return any(removed)


def _share(sizes: Sequence[int], total: int) -> int | None:
    """The most rows a group may keep so that all fit in `total`; None when they already do."""
    left = total
    for index, size in enumerate(sorted(sizes)):
        share = left // (len(sizes) - index)
        if size > share:
            return share
        left -= size  # a small group keeps everything; the rest is shared by the larger ones
    return None


def _keep_newest(db: sqlite3.Connection, room: str, kind: str, keep: int) -> bool:
    """Delete the group's rows past its newest `keep`, except waiting ones, and move its mark.

    A conflict's key holds the time it was seen, so it can't come again: it goes with its row.
    """
    gone = db.execute(
        "DELETE FROM events WHERE brief != ? AND seq IN (SELECT seq FROM events "
        "WHERE room=? AND kind=? ORDER BY seq DESC LIMIT -1 OFFSET ?) RETURNING seq, key",
        (BRIEF_PENDING, room, kind, keep),
    ).fetchall()
    if gone:
        spent = [(room, key) for _, key in gone if key.startswith("conflict:")]
        db.executemany("DELETE FROM seen WHERE room=? AND key=?", spent)
        db.execute(
            "INSERT INTO trimmed VALUES (?, ?, ?) "
            "ON CONFLICT(room, kind) DO UPDATE SET seq=MAX(seq, excluded.seq)",
            (room, kind, max(seq for seq, _ in gone)),
        )
    return bool(gone)
