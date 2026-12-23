"""The /events routes: read the feed and its unread counts, and mark a thread read.

`/events/read` is CONSOLE_ONLY: an agent must not clear the owner's unread badge.
"""

from typing import Any

from signal_rooms.checks import (
    CheckError,
    check_object,
    hex_field,
    int_field,
    list_field,
    one_of,
    text_field,
)
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.events import DEFAULT_PAGE, KINDS, MAX_PAGE, EventError
from signal_rooms.store import StoreError, get_room
from signal_rooms.sync import ROOM_NOT_READY

MAX_CURSOR_CHARS = 64
_ROOM = hex_field(64)


def _check(body: dict[str, Any], required: dict, optional: dict | None = None) -> dict:
    try:
        return check_object(body, required, optional or {})
    except CheckError as error:
        raise ServiceError(str(error)) from error


def _in_room(context: DaemonContext, room_id: str) -> bool:
    """Whether we're a member of a live room with this id on this PC. False only when we know
    we aren't: not in the rooms index, left or ended there, or kicked or ended in the log.

    Raises:
        ServiceError: it can't be told yet (a join is under way, the index is unreadable, sync
            isn't up, or the room isn't loaded or its log is unreadable or behind the index).
    """
    try:
        entry = get_room(context.state_dir, room_id)
    except StoreError as error:
        raise ServiceError(ROOM_NOT_READY) from error
    if entry is None or entry.status in ("removed", "ended"):
        return False
    # The index says "pending" until a join is complete, even once the log shows us as a member.
    if entry.status == "pending":
        raise ServiceError(ROOM_NOT_READY)
    engine = context.components.get("sync")
    room = None if engine is None else engine.rooms.get(room_id)
    if room is not None and room.content_open():
        return True
    if room is not None and (room.ended or room.own_status() == "kicked"):
        return False
    raise ServiceError(ROOM_NOT_READY)


def _list(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    optional = {
        "since": text_field(MAX_CURSOR_CHARS),
        "limit": int_field(1, MAX_PAGE),
        "room": _ROOM,
        "kinds": list_field(one_of(*KINDS), len(KINDS), min_items=1),
    }
    data = _check(body, {}, optional)
    feed = context.component("events")
    room = data.get("room")
    try:
        reply = feed.page(
            data.get("since"), data.get("limit", DEFAULT_PAGE), room, data.get("kinds", ())
        )
    except EventError as error:
        raise ServiceError(str(error)) from error
    # The log shows an end before the feed has stored the room's last messages, so a room that
    # reads as out can still show a last message later.
    if room is not None:
        reply["in_room"] = _in_room(context, room)
    return reply


def _unread(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    _check(body, {})
    return {"rooms": context.component("events").unread()}


def _read(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    required = {
        "room": _ROOM,
        "thread": one_of("chat", "agent", "events"),
        "cursor": text_field(MAX_CURSOR_CHARS),
    }
    data = _check(body, required)
    try:
        context.component("events").mark_read(data["room"], data["thread"], data["cursor"])
    except EventError as error:
        raise ServiceError(str(error)) from error
    return {}


ROUTES = [
    Route("/events/list", _list),
    Route("/events/unread", _unread),
    Route("/events/read", _read, CONSOLE_ONLY),
]
