"""Rooms on the phone door: the handlers for the six rooms routes it has, and their trimming.

A phone reads the list, a room and its threads, holds a watch lease, sends a chat line and
moves its own read mark. It gets no local path, no permission to act and none of the daemon's
own error words. The service behind these is the cut one (`RoomsService.for_phone`), so it
could send nothing else even if a route here tried.
"""

import functools
from typing import Any

from aiohttp import web

from signal_console.rooms import RoomsError, only_fields
from signal_console.rooms.actions import HELD, PLAIN, Action, message_value
from signal_console.rooms.reads import read_listing, read_thread
from signal_console.server.remote.access import PHONE_KEY
from signal_console.server.routes import Handler, Route
from signal_console.server.routes.rooms.common import read_body, room_of, service_of
from signal_console.server.routes.rooms.room import asked_parts, room_reply
from signal_console.server.routes.rooms.watch import post_watch
from signal_console.server.routes.rooms.writes.common import answer

# The only parts of a room's detail a phone may ask for.
PHONE_PARTS = frozenset({"head", "members", "agent"})
# The only room events a phone's stream carries. `room.notice` and any new one stay on the PC.
PHONE_ROOM_EVENTS = frozenset(
    {
        "room.chat",
        "room.agent",
        "room.typing",
        "room.receipt",
        "room.presence",
        "room.working",
        "room.changed",
        "room.unread",
    }
)
PART_ON_PC_WORDS = "That part is only on the PC."
TOO_MANY_WORDS = "too many messages from the phone; wait a minute"
REFUSED_WORDS = "The rooms daemon refused that (the details are on the PC)."
PART_FAILED_WORDS = "Couldn't read this (the details are on the PC)."
AGENT_ERROR_WORDS = "The room agent hit a problem (the details are on the PC)."

_ACTIONS = {action.tail: action for action in (*PLAIN, *HELD)}


def trimmed(value: Any) -> Any:
    """A copy of a reply or event with nothing a phone mustn't have: every `folder` and
    `filesFolder` null, every `you.canAct` false, the room agent's last error in our words.
    Never changes `value`, which may be held for the next reader."""
    if isinstance(value, list):
        return [trimmed(item) for item in value]
    if not isinstance(value, dict):
        return value
    out = {key: trimmed(item) for key, item in value.items()}
    if "folder" in out:
        out["folder"] = None
    if "filesFolder" in out:  # a direct message's row
        out["filesFolder"] = None
    if isinstance(out.get("canAct"), dict):
        out["canAct"] = dict.fromkeys(out["canAct"], False)
    if out.get("lastError"):
        out["lastError"] = AGENT_ERROR_WORDS
    return out


def phone_error(error: RoomsError) -> web.Response:
    """The error as a phone sees it: `{error, code}` and the same status, so the page can
    still tell "not sent" from "couldn't tell". No `fix`, `command` or `extra`."""
    words = REFUSED_WORDS if error.is_unlisted else error.words
    return web.json_response({"error": words, "code": error.code}, status=error.status)


def _phone_route(handler: Handler) -> Handler:
    """`rooms_route` for the phone: a RoomsError is answered by `phone_error`."""

    @functools.wraps(handler)
    async def handle(request: web.Request) -> web.StreamResponse:
        try:
            return await handler(request)
        except RoomsError as error:
            return phone_error(error)

    return handle


def _trimmed_part(part: dict[str, Any]) -> dict[str, Any]:
    """A failed part keeps only its code: its words, fix and command may be the daemon's."""
    if part.get("ok") is not False:
        return trimmed(part)
    failed = {"ok": False, "error": PART_FAILED_WORDS}
    return failed | ({"code": part["code"]} if "code" in part else {})


@_phone_route
async def phone_rooms(request: web.Request) -> web.Response:
    """The list, trimmed."""
    listing = trimmed(await read_listing(service_of(request)))
    # The PC saves the last room opened; one the phone doesn't list may be a direct message.
    if listing["lastRoom"] not in {row["id"] for row in listing["rooms"]}:
        listing["lastRoom"] = None
    return web.json_response(listing)


@_phone_route
async def phone_room(request: web.Request) -> web.Response:
    """The head and the parts in `PHONE_PARTS`; 403 for any other, before anything is read."""
    # The id first: `/api/rooms/settings` and the like land here and must be a 404.
    room = room_of(request)
    if not set(request.query.get("parts", "head").split(",")) <= PHONE_PARTS:
        return web.json_response({"error": PART_ON_PC_WORDS, "code": "refused"}, status=403)
    reply = await room_reply(service_of(request), room, asked_parts(request))
    head = trimmed(reply.pop("head"))
    return web.json_response(
        {"head": head, **{name: _trimmed_part(part) for name, part in reply.items()}}
    )


@_phone_route
async def phone_thread(request: web.Request) -> web.Response:
    """A page of a thread, as the local route."""
    room = room_of(request)
    return web.json_response(await read_thread(service_of(request), room, request.query))


@_phone_route
async def phone_chat(request: web.Request) -> web.Response:
    """A chat line, as the local route; 429 past 20 a minute, shared with Main's sends."""
    action: Action = _ACTIONS["{room}/chat"]
    # Checked before it is counted, so a refused body doesn't use up the cap.
    room_of(request)
    body = await read_body(request)
    only_fields(body, action.fields)
    message_value(body, "text")
    if not request.app[PHONE_KEY].sends.try_add():
        return web.json_response({"error": TOO_MANY_WORDS, "code": "busy"}, status=429)
    return await answer(request, action)


@_phone_route
async def phone_read(request: web.Request) -> web.Response:
    """Move your own read mark, as the local route."""
    return await answer(request, _ACTIONS["{room}/read"])


# The handler of every rooms route the door has; app.py refuses to start if one is missing.
ROOM_HANDLERS: dict[Route, Handler] = {
    ("GET", "/api/rooms"): phone_rooms,
    ("GET", "/api/rooms/{room}"): phone_room,
    ("GET", "/api/rooms/{room}/thread"): phone_thread,
    # Its only errors are ours (a bad body or id), and it calls no daemon.
    ("POST", "/api/rooms/{room}/watch"): post_watch,
    ("POST", "/api/rooms/{room}/chat"): phone_chat,
    ("POST", "/api/rooms/{room}/read"): phone_read,
}
