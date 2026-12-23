"""One room's row in the list: a member's room (RoomRow) or a join still waiting (JoiningRow).

Part of rooms/reads.
"""

import time
from typing import Any

from signal_console.rooms import RoomEntry
from signal_console.rooms.reads.calls import (
    NONE,
    Answer,
    RoomReads,
    checked,
    count_or_none,
    full_auto,
    online_count,
    page_json,
    room_mode,
    rows,
    sync_row,
    together,
)
from signal_console.rooms.reads.features import CLOSED, NO_FULL_AUTO, NO_REQUESTS, NO_SHARES
from signal_console.rooms.shapes import (
    NAME_CHARS,
    iso,
    join_state,
    line,
    membership,
    own_words,
    placed_time,
    role_of,
    standing,
    unread,
)


async def joining_row(reads: RoomReads, entry: RoomEntry) -> dict[str, Any]:
    """JoiningRow for a pending room; `stage` is None when its status can't be read."""
    status = await reads.maybe("/join/status")

    def stage(reply: dict[str, Any] | None) -> str | None:
        # This row is drawn only while the list says pending, so we aren't known to be in yet.
        said = join_state(reply)["stage"] if reply else None
        return "syncing" if said == "joined" else said

    def votes_left(reply: dict[str, Any] | None) -> int | None:
        votes = join_state(reply)["votes"]
        return len(votes["waitingOn"]) if votes else None

    return page_json(
        room=entry.id,
        name=status.hint(join_state)["name"] or line(entry.name, NAME_CHARS),
        stage=checked(stage, status),
        votesLeft=checked(votes_left, status),
    )


async def _answers(reads: RoomReads, entry: RoomEntry) -> list[Answer]:
    """view, presence, requests, access, shares, chat: all asked at once."""
    if entry.status in CLOSED:
        view = await reads.maybe("/admin/view")
        return [view, NONE, NO_REQUESTS, NO_FULL_AUTO, NO_SHARES, NONE]
    return await together(
        reads.maybe("/admin/view"),
        reads.maybe("/presence/view"),
        reads.maybe("/join/requests", if_missing=NO_REQUESTS),
        reads.maybe("/agent/access", if_missing=NO_FULL_AUTO),
        reads.maybe("/code/share/pending", if_missing=NO_SHARES),
        _newest_message(reads, entry),
    )


async def _newest_message(reads: RoomReads, entry: RoomEntry) -> Answer:
    """Only asked for when the room list doesn't say when something last happened."""
    if entry.last_activity:
        return NONE
    return await reads.maybe("/chat/list", thread="chat", limit=1)


async def room_row(reads: RoomReads, entry: RoomEntry, shared: RoomReads) -> dict[str, Any]:
    """RoomRow. `shared` has the reads that are about every room at once.

    Raises:
        RoomsError: The daemon can't be talked to.
    """
    sync, feed, (view, presence, requests, access, shares, chat) = await together(
        shared.maybe("/sync/status"), shared.maybe("/events/unread"), _answers(reads, entry)
    )

    def stand(view_reply: dict[str, Any] | None, status: dict[str, Any] | None) -> dict[str, Any]:
        # Presence only fills in for a missing sync row, which already makes this unknown.
        seen = presence.hint(lambda reply: reply)
        synced = sync_row(status, entry.id)
        verdict = membership(*own_words(entry.status, view_reply, synced))
        return standing(verdict, view_reply, synced, seen)

    def last_activity(reply: dict[str, Any] | None) -> str | None:
        messages = rows(reply, "messages")
        newest = messages[-1] if messages else None
        sent = (placed_time(newest) or iso(newest.get("ts"))) if newest else None
        last = entry.last_activity or sent
        # A message's time is its sender's claim: a fast clock mustn't pin a room to the top.
        return min(last, iso(time.time())) if last else None

    return page_json(
        id=entry.id,
        name=view.hint(lambda reply: line((reply or {}).get("name"), NAME_CHARS))
        or line(entry.name, NAME_CHARS),
        mode=checked(room_mode, view),
        role=checked(lambda reply: reply and role_of(reply["you"]["role"]), view),
        online=checked(online_count, presence),
        members=checked(lambda reply: count_or_none(reply, "members"), view),
        unread=checked(lambda reply: reply and unread(reply["rooms"].get(entry.id)), feed),
        toVote=checked(_to_vote, requests),
        sharesWaiting=checked(lambda reply: count_or_none(reply, "pending"), shares),
        fullAuto=checked(full_auto, access),
        standing=checked(stand, view, sync),
        lastActivity=checked(last_activity, chat),
    )


def _to_vote(reply: dict[str, Any] | None) -> int | None:
    return None if reply is None else sum(r["you_can_vote"] for r in rows(reply, "requests"))
