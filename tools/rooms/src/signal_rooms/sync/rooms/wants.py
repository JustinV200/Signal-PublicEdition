"""What we still want from a peer: log entries, items by author, items and fields by hash.

Part of sync/rooms. Pure reads over an OpenRoom's stores (each takes the room's lock), used by the
handlers to see that a peer is ahead and by the puller to build its requests.
"""

import time
from collections.abc import Collection
from typing import Any

from signal_rooms.content import ACCEPT
from signal_rooms.sync.drops import allows
from signal_rooms.sync.rooms.item_heads import unsynced_item_heads
from signal_rooms.sync.rooms.room import OpenRoom

MAX_WANT_ENTRIES = 256
MAX_AFTER_ROWS = 64
MAX_FETCH_HASHES = 256
FIELDS_RETRY_S = 600.0  # don't ask again for the same missing fields within this time


def wanted_entries(room: OpenRoom, their_tips: list[str], skip: Collection[str] = ()) -> list[str]:
    """Log hashes to ask for: their tips we lack, parents our entries name and log heads our
    waiting member items name (sorted).

    `skip`: hashes the gate already skipped in this pull (asking again would bring them again).
    """
    with room.lock:
        lacking = {h for h in their_tips if room.log.get(h) is None}
        heads = unsynced_item_heads(room.items, room.view, room.log)
        wanted = lacking | set(room.log.missing()) | heads
        return sorted(wanted - set(skip))[:MAX_WANT_ENTRIES]


def after_rows(room: OpenRoom, item_heads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`{author, aseq}` rows for `want_items`: authors whose head we lack, from our last one.

    Our own head that we lack at a number we already used (a clash) is asked for too, so that we
    come to hold it.
    """
    with room.lock:
        store, rows = room.items.store, []
        for head in item_heads:
            last = store.index.last_of(head["author"])
            ours = last.body["aseq"] if last else 0
            if store.get(head["hash"]) is not None:
                continue
            if head["author"] == room.own_key:
                ours = min(ours, head["aseq"] - 1)
            if head["aseq"] > ours:
                rows.append({"author": head["author"], "aseq": ours})
        return rows[:MAX_AFTER_ROWS]


def is_behind(room: OpenRoom, log_tips: list[str], item_heads: list[dict[str, Any]]) -> bool:
    """Whether a peer's tips show something we lack (an unknown entry or a newer item)."""
    with room.lock:
        if any(room.log.get(h) is None for h in log_tips):
            return True
        return bool(after_rows(room, item_heads))


def is_caught_up(
    room: OpenRoom,
    theirs: dict[str, Any],
    skipped: Collection[str],
) -> bool:
    """Whether we hold all a member showed us in its `heads` reply `theirs`, our own items too.

    Our own last item there must be one we hold, by hash: the same number can be another item.
    A member that shows none while we hold items of our own doesn't count: it can't vouch that we
    know the last number we used. Only our own waiting items' log heads count, so another
    member's item naming a head nobody has can't keep a room held.
    """
    with room.lock:
        lacking = {h for h in theirs["log"] if room.log.get(h) is None}
        own_heads = unsynced_item_heads(room.items, room.view, room.log, room.own_key)
        if (lacking | set(room.log.missing()) | own_heads) - set(skipped):
            return False
        head = next((h for h in theirs["items"] if h["author"] == room.own_key), None)
        if head is None:
            return room.items.store.index.last_of(room.own_key) is None
        return room.items.store.get(head["hash"]) is not None


def fetch_hashes(room: OpenRoom, node: str, now: float | None = None) -> list[str]:
    """Item hashes to ask member `node` for by hash: missing links, and fields our mode may hold.

    A hash asked of that node in the last ten minutes is left out, until items come back or our
    mode changes (`OpenRoom.refresh` clears the memory). Asked per node, because a peer that is
    behind on our opt-in sends a stub, and another peer may still send the fields.
    """
    now = time.monotonic() if now is None else now
    with room.lock:
        mode, store = room.own_mode(), room.items.store
        fields = [
            h
            for h in room.items.missing_fields()
            if (record := store.get(h)) is not None and allows(record.body["type"], mode)
        ]
        wanted = [*room.items.missing_links(), *fields]
        fresh = [
            h for h in wanted if now - room.asked.get((h, node), -FIELDS_RETRY_S) >= FIELDS_RETRY_S
        ]
        fresh = fresh[:MAX_FETCH_HASHES]
        room.asked.update({(h, node): now for h in fresh})
        return fresh


def has(room: OpenRoom, hashes: list[str]) -> dict[str, list[str]]:
    """Which of `hashes` are accepted items, and which of those we hold the fields of."""
    with room.lock:
        verdicts = (room.items.verdict(h) for h in hashes)
        accepted = [h for h, v in zip(hashes, verdicts, strict=True) if v and v.status == ACCEPT]
        held = [h for h in accepted if room.items.store.fields(h) is not None]
        return {"accepted": accepted, "with_fields": held}
