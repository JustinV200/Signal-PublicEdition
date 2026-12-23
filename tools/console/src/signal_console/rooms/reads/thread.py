"""A page of a room's chat or agent thread (ThreadPage).

Part of rooms/reads.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms import RoomsError, RoomsService, bad_request
from signal_console.rooms.errors import is_dm
from signal_console.rooms.reads.calls import (
    NONE,
    ExtraLimits,
    RoomReads,
    checked,
    page_json,
    shaped,
    together,
)
from signal_console.rooms.reads.dms import find_dm, members_of
from signal_console.rooms.shapes import names_of, room_message, seen_rows

THREADS = ("chat", "agent")
DEFAULT_LIMIT = 50
MAX_LIMIT = 200
BEFORE_CHARS = 100


def _page_of(query: Mapping[str, str]) -> dict[str, Any]:
    """The /chat/list fields the query asks for (RoomsError `bad_request` for odd ones)."""
    thread = query.get("thread", "chat")
    if thread not in THREADS:
        raise bad_request("thread must be chat or agent")
    text = query.get("limit", str(DEFAULT_LIMIT))
    # Plain digits only: int() also takes "+5", " 5" and "1_0".
    plain = len(text) <= len(str(MAX_LIMIT)) and text.isascii() and text.isdigit()
    if not plain or not 1 <= int(text) <= MAX_LIMIT:
        raise bad_request(f"limit must be a whole number from 1 to {MAX_LIMIT}")
    fields: dict[str, Any] = {"thread": thread, "limit": int(text)}
    before = query.get("before")
    if before is not None:
        if not 0 < len(before) <= BEFORE_CHARS:
            raise bad_request(f"before must be 1 to {BEFORE_CHARS} characters")
        fields["before"] = before
    return fields


def _other_in(reply: dict[str, Any] | None, room: str) -> dict[str, Any] | None:
    """The other person of the direct message `room`, as a member list; None without a row."""
    if reply is None:
        return None
    try:
        row, _ = find_dm(reply, room)
    except RoomsError:  # not listed: presence's names stand
        return None
    return members_of(row)


async def read_thread(service: RoomsService, room: str, query: Mapping[str, str]) -> dict[str, Any]:
    """ThreadPage; names and seen lines are extras.

    Raises:
        RoomsError: `bad_request`, `no_room`, or /chat/list failed.
    """
    fields = _page_of(query)
    reads = RoomReads(service.client, room)
    page = await reads.get("/chat/list", **fields)
    extras = reads.limited(ExtraLimits())  # a hung one mustn't hold back the messages
    view, presence = await together(extras.maybe("/admin/view"), extras.maybe("/presence/view"))
    if view.error and view.error.code == "no_room":
        raise view.error  # it isn't open: /chat/list then answers as if nobody had written
    other: dict[str, Any] | None = None
    if view.error and is_dm(view.error):  # whoever left a direct message isn't in presence
        listed = await extras.maybe("/dm/list") if reads.client.may("/dm/list") else NONE
        other = listed.hint(lambda reply: _other_in(reply, room))
    # As the live lines do, names come from presence too; the view's win.
    names = names_of(
        other,
        presence.hint(lambda reply: {"members": (reply or {}).get("members")}),
        view.hint(lambda reply: reply),
    )
    messages = shaped(page, "messages", room_message, names)
    return page_json(
        messages=messages,
        next=page["next"],
        # Those the daemon couldn't read, and those we can't show.
        skipped=page["skipped"] + len(page["messages"]) - len(messages),
        seen=checked(
            lambda reply: seen_rows(reply and reply["seen"][fields["thread"]], names), presence
        ),
    )
