"""A room's head (RoomHead): who we are in it, how it stands and what waits on us.

Part of rooms/reads.
"""

from typing import Any

from signal_console.rooms import RoomsError
from signal_console.rooms.errors import is_dm
from signal_console.rooms.reads.calls import (
    NONE,
    Field,
    RoomReads,
    checked,
    count_or_none,
    full_auto,
    online_count,
    page_json,
    room_mode,
    rows,
    shaped,
    shaped_or_none,
    sync_row,
    together,
)
from signal_console.rooms.reads.dms import read_dm_head
from signal_console.rooms.reads.features import (
    CLOSED,
    NO_FULL_AUTO,
    NO_REQUESTS,
    NO_SHARES,
    NO_SUGGESTIONS,
)
from signal_console.rooms.shapes import (
    NAME_CHARS,
    is_unsettled,
    join_request,
    last_synced,
    line,
    membership,
    own_words,
    role_of,
    room_can,
    standing,
    suggestion,
    your_mode,
)


def _is_syncing(row: dict[str, Any] | None) -> bool:
    """Someone is connected but nothing has come from any member yet."""
    linked = any(peer["kind"] == "member" and peer["online"] for peer in rows(row, "peers"))
    return linked and last_synced(row) is None


async def _waiting(reads: RoomReads, view: dict[str, Any]) -> list[Any]:
    """presence, access, requests, shares, suggestions; none of them for a room we are out of."""
    if view.get("index_status") in CLOSED:
        return [NONE, NO_FULL_AUTO, NO_REQUESTS, NO_SHARES, NO_SUGGESTIONS]
    return await together(
        reads.maybe("/presence/view"),
        reads.maybe("/agent/access", if_missing=NO_FULL_AUTO),
        reads.maybe("/join/requests", if_missing=NO_REQUESTS),
        reads.maybe("/code/share/pending", if_missing=NO_SHARES),
        reads.maybe("/join/invite/suggestions", if_missing=NO_SUGGESTIONS),
    )


async def read_head(reads: RoomReads) -> dict[str, Any]:
    """RoomHead. /admin/view is required; pass limited `reads` for the extras.

    Raises:
        RoomsError: `no_room`, the view's refusal, or the daemon can't be talked to.
    """
    try:
        view, room = await reads.view(), reads.room or ""
    except RoomsError as error:
        if not is_dm(error):
            raise
        return await read_dm_head(reads)
    index, sync, waiting = await together(
        reads.maybe_index(), reads.maybe("/sync/status"), _waiting(reads, view)
    )
    presence, access, requests, shares, suggestions = waiting
    # Raises `no_room` for a room that has left a list we could read.
    entry = index.hint(lambda found: found and found.find(room))
    row = sync.hint(lambda status: sync_row(status, room))
    # The view carries these two as well, so neither is lost without the list.
    name = line(view.get("name"), NAME_CHARS) or line(entry.name if entry else "", NAME_CHARS)
    mode = room_mode(view) or "chat_only"
    you = view["you"]
    words = own_words(entry.status if entry else None, view, row)
    verdict = membership(*words)
    stand = standing(verdict, view, row, presence.hint(lambda reply: reply))
    return page_json(
        id=room,
        name=name,
        kind="room",
        mode=mode,
        yourMode=your_mode(view, row, verdict) or mode,  # without the sync row, our member row's
        you={"key": you["key"], "role": role_of(you["role"]), "canAct": room_can(view, verdict)},
        online=checked(online_count, presence),
        memberCount=len(rows(view, "members")),
        lastSynced=checked(lambda _: last_synced(row), sync),
        syncing=checked(lambda _: _is_syncing(row), sync),
        fullAuto=checked(full_auto, access),
        # Named also while the sources haven't settled, so the page reads once more.
        standing=Field(stand, sync.is_known and not is_unsettled(*words)),
        requests=checked(lambda r: shaped_or_none(r, "requests", join_request), requests),
        suggestions=checked(lambda r: shaped(r, "suggestions", suggestion), suggestions),
        # The daemon keeps it true in a room that ended, for a member who never opted in.
        optInNeeded=verdict == "member" and view["opt_in_needed"],
        recoveryCodeWaiting=view["recovery_code_waiting"],
        sharesWaiting=checked(lambda r: count_or_none(r, "pending"), shares),
        folder=checked(lambda _: entry.folder if entry else None, index),
        dm=None,
    )
