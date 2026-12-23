"""Blanking events whose item the room no longer accepts (and bringing them back), or whose room
is no longer ours.

Part of events/store. The row keeps its number and place, so cursors aren't affected. Every
function runs inside the caller's transaction.
"""

import json
import sqlite3
from collections.abc import Collection

from signal_rooms.events.model import dump_data, is_own_removal
from signal_rooms.events.store.states import BRIEF_PENDING, BRIEF_WITHDRAWN

# Keys made from content items: the prefix, then the hash of each item the event quotes.
_ITEM_PREFIXES = frozenset({"item", "overlap"})
_BLANK = {"text": "", "path": "", "agent": "", "task": "", "shared": []}  # what a member wrote
_NOT_UNREAD = ""  # the `thread` of a row that isn't counted
# The `withdrawn` column: a refused item may come back, a room that left us doesn't restore.
_REFUSED, _ROOM_GONE = 1, 2


def withdraw_refused(db: sqlite3.Connection, room: str, accepted: Collection[str]) -> int:
    """Withdraw the room's rows that quote an item whose hash isn't in `accepted`; returns how
    many."""
    rows = db.execute("SELECT seq, key FROM events WHERE room=? AND withdrawn=0", (room,))
    refused = [seq for seq, key in rows.fetchall() if not _is_backed(key, accepted)]
    for seq in refused:
        _blank(db, seq, _BLANK, _REFUSED)
    return len(refused)


def remove_room_text(db: sqlite3.Connection, room: str) -> None:
    """Blank all the room's events for good, but not the line saying we were removed."""
    blank = {**_BLANK, "name": ""}  # a joiner's or our own share's name
    rows = db.execute("SELECT seq, kind, data FROM events WHERE room=?", (room,))
    for seq, kind, data in rows.fetchall():
        if not is_own_removal(kind, json.loads(data)):
            _blank(db, seq, blank, _ROOM_GONE)


def _blank(db: sqlite3.Connection, seq: int, blank: dict, mark: int) -> None:
    """Empty the row's member text, unread count and waiting brief entry."""
    (text,) = db.execute("SELECT data FROM events WHERE seq=?", (seq,)).fetchone()
    data = json.loads(text)
    data.update({name: empty for name, empty in blank.items() if name in data})
    if "truncated" in data:
        data["truncated"] = False
    data["withdrawn"] = True
    db.execute(
        "UPDATE events SET withdrawn=?, data=?, thread=?, "
        "brief=CASE brief WHEN ? THEN ? ELSE brief END WHERE seq=?",
        (mark, dump_data(data), _NOT_UNREAD, BRIEF_PENDING, BRIEF_WITHDRAWN, seq),
    )


def _is_backed(key: str, accepted: Collection[str]) -> bool:
    """Whether every item the event quotes is accepted (true for events that quote none)."""
    prefix, *hashes = key.split(":")
    return prefix not in _ITEM_PREFIXES or all(item in accepted for item in hashes)


def withdrawn_keys(db: sqlite3.Connection, room: str) -> dict[str, int]:
    """Event key -> number of the room's rows that may come back."""
    sql = "SELECT key, seq FROM events WHERE room=? AND withdrawn=?"
    return dict(db.execute(sql, (room, _REFUSED)).fetchall())


def restore(db: sqlite3.Connection, seq: int, data: str, thread: str, brief: int) -> bool:
    """Give a withdrawn row its `data` (JSON) and unread `thread` back. One that was waiting for
    the brief takes the state `brief`; returns whether it waits again."""
    (state,) = db.execute(
        "UPDATE events SET withdrawn=0, data=?, thread=?, "
        "brief=CASE brief WHEN ? THEN ? ELSE brief END WHERE seq=? RETURNING brief",
        (data, thread, BRIEF_WITHDRAWN, brief, seq),
    ).fetchone()
    return state == BRIEF_PENDING
