"""The room's log as rows for the console: placed, dropped (with the reason) and waiting.

Part of membership/admin/read. Replays the stored entries itself so it can show why an entry
was dropped.
"""

from typing import Any

from signal_rooms.identity import fingerprint
from signal_rooms.log.order import replay
from signal_rooms.log.recovery import ROOM_RULES
from signal_rooms.membership.admin.deps import AdminDeps, open_room

DEFAULT_LIMIT = 100
MAX_LIMIT = 500


def _row(record: Any, state: str, reason: str | None, index: int | None) -> dict[str, Any]:
    body = record.body
    return {
        "hash": record.hash,
        "op": body["op"],
        "author": record.author,
        "fingerprint": fingerprint(bytes.fromhex(record.author)),
        "seq": body["seq"],
        "ts": body["ts"],
        "parent": body["parent"],
        "state": state,
        "reason": reason,
        "index": index,
    }


def placed_row(record: Any, index: int) -> dict[str, Any]:
    """The row of a placed entry at `index` in the room's order."""
    return _row(record, "placed", None, index)


def log_page(
    deps: AdminDeps, room_id: str, limit: int = DEFAULT_LIMIT, offset: int = 0
) -> dict[str, Any]:
    """`{rows, counts}` of the room's stored log.

    `rows` holds at most `limit` entries after skipping `offset`: newest placed first, then
    dropped ones (with their reason), then waiting ones. `counts` (`placed`, `dropped`, `waiting`)
    covers the whole log, so a reader of a short page knows what it left out.

    Raises:
        AdminError: the room can't be opened.
    """
    room = open_room(deps, room_id)
    with room.lock:
        records = {h: r for h in room.log.hashes() if (r := room.log.get(h)) is not None}
    result = replay(records.values(), ROOM_RULES)
    placed = [placed_row(records[h], i) for i, h in reversed(list(enumerate(result.order)))]
    by_newest = sorted(result.dropped.items(), key=lambda kv: (-records[kv[0]].body["ts"], kv[0]))
    rows = placed + [_row(records[h], "dropped", reason, None) for h, reason in by_newest]
    rows += [_row(records[h], "waiting", None, None) for h in result.waiting]
    counts = {
        "placed": len(result.order),
        "dropped": len(result.dropped),
        "waiting": len(result.waiting),
    }
    return {"rows": rows[offset : offset + max(1, min(limit, MAX_LIMIT))], "counts": counts}
