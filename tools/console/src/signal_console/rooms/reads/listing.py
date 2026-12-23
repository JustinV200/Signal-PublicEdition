"""The room list: every room, the invites and the joins still waiting (RoomsListing).

Part of rooms/reads. Held briefly, so the page and the frame's provider share one set of calls.
"""

from typing import Any

from signal_console.rooms import RoomsService, room_index
from signal_console.rooms.reads.calls import (
    ExtraLimits,
    Field,
    RoomReads,
    checked,
    page_json,
    shaped,
    together,
)
from signal_console.rooms.reads.dms import dm_fields, dm_list
from signal_console.rooms.reads.list_row import joining_row, room_row
from signal_console.rooms.shapes import invite_row


async def read_listing(service: RoomsService) -> dict[str, Any]:
    """RoomsListing, shared by callers for a short time.

    Raises:
        RoomsError: The daemon is down, or the room list can't be read.
    """
    return await service.listing_hold.get(lambda: _read(service))


async def _last_room(service: RoomsService) -> str | None:
    try:
        return (await service.ui.read()).last_room
    except OSError:  # RoomsUiState logs it; only which room opens first is lost
        return None


def _to_vote(rows: list[dict[str, Any]], is_whole: bool) -> Field:
    """The sum over the rooms that could be checked; None when that is 0 but one couldn't be."""
    is_known = is_whole and all("toVote" not in row["unchecked"] for row in rows)
    total = sum(row["toVote"] or 0 for row in rows)
    return Field(total if total or is_known else None, is_known)


async def _read(service: RoomsService) -> dict[str, Any]:
    client = service.client
    # Required. rooms.json can be read while the daemon is dead, but any extra below then
    # raises `daemon_down`, so that is an error too and not a list of blanks.
    index = await room_index(client)
    limits = ExtraLimits()  # one set for every extra of the list
    shared = RoomReads(client).limited(limits)

    def reads(room: str) -> RoomReads:
        return RoomReads(client, room).limited(limits)

    pending = [entry for entry in index.entries if entry.status == "pending"]
    ours = [entry for entry in index.entries if entry.status != "pending"]
    feed, invites, direct, last_room, rooms, joining = await together(
        shared.maybe("/events/unread"),
        shared.maybe("/join/invites"),
        dm_list(shared),
        _last_room(service),
        together(*(room_row(reads(entry.id), entry, shared) for entry in ours)),
        together(*(joining_row(reads(entry.id), entry) for entry in pending)),
    )
    # Newest first, rooms without a time last, ties by name (both sorts are stable).
    ordered = sorted(rooms, key=lambda row: row["name"].casefold())
    ordered.sort(key=lambda row: row["lastActivity"] or "", reverse=True)
    counted = [row["unread"] for row in ordered if row["unread"] is not None]
    # Mentions are already counted inside chat and agent.
    unread = sum(c["chat"] + c["agent"] for c in counted)
    return page_json(
        rooms=Field(ordered, index.is_whole),  # a row left out may have been any room
        **await dm_fields(direct, reads),
        invites=checked(lambda reply: shaped(reply, "invites", invite_row), invites),
        joining=Field(joining, index.is_whole),
        lastRoom=last_room,
        toVote=_to_vote(ordered, index.is_whole),
        unread=Field(unread, feed.is_known and index.is_whole),
    )
