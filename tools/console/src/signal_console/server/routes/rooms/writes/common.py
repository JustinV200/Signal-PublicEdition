"""Turns an `Action` into its route. Not a route module (`ROUTES = ()`)."""

from functools import partial

from aiohttp import web

from signal_console.rooms import RoomsError, RoomsService, only_fields
from signal_console.rooms.actions import Action, Call
from signal_console.rooms.power import Denied, NoAnswer
from signal_console.server.routes.registry import LOCAL, REMOTE, RouteSpec
from signal_console.server.routes.rooms.common import (
    read_body,
    record,
    room_of,
    rooms_route,
    service_of,
)

ROUTES = ()
# The only writes the phone door has too: a chat line and your own read mark.
PHONE_TAILS = frozenset({"{room}/chat", "{room}/read"})
UNSENT_WORDS = "The rooms daemon didn't answer, so this wasn't sent. Try again in a moment."


async def answer(request: web.Request, action: Action) -> web.Response:
    """Run `action` for this request and tell the pages what to re-read.

    Returns:
        200 `{ok: true, …}`, or 200 `{ok: false, denied, …}` when the dialog didn't end in Allow.

    Raises:
        RoomsError: The request, the daemon or the write failed (`rooms_route` answers it).
    """
    room = room_of(request) if "{room}" in action.tail else None
    body = await read_body(request)
    only_fields(body, action.fields)
    service = service_of(request)
    try:
        reply = await action.run(Call(service, room, body, partial(record, request)))
    except Denied as denied:
        return web.json_response(denied.body())
    except NoAnswer:  # it may have happened, so the pages look again
        _publish(service, room, action)
        raise
    except RoomsError as error:
        # Every write that went out raises NoAnswer, so these came from a read: the page
        # mustn't take them as "it may have happened". Not "nothing changed": `grants` may
        # have saved some before this one (`extra` says which).
        if error.code in ("daemon_timeout", "daemon_error"):
            raise RoomsError(409, "busy", UNSENT_WORDS, extra=error.extra) from None
        raise
    _publish(service, room, action)
    return web.json_response({"ok": True, **reply})


def _publish(service: RoomsService, room: str | None, action: Action) -> None:
    if action.changed:
        service.changed(room, *action.changed)


def action_route(action: Action) -> RouteSpec:
    """The POST route of `action`.

    Its door is LOCAL unless its tail is in `PHONE_TAILS`: a write may sign or ask, and the
    phone does neither. There is no argument for it, so no action file can open itself. A route
    the phone door has also needs its own handler in `server/remote`, or the console won't start.
    """

    @rooms_route
    async def handle(request: web.Request) -> web.Response:
        return await answer(request, action)

    door = REMOTE if action.tail in PHONE_TAILS else LOCAL
    return RouteSpec("POST", f"/api/rooms/{action.tail}", handle, door)
