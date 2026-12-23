"""The /presence routes: view a room's presence, report typing and reading, set the switches.

Only `/presence/view` is open to every caller. The others speak for the user (and reading leads
to a signed item), so they are CONSOLE_ONLY.
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.chat import ChatError
from signal_rooms.checks import CheckError, bool_field, check_object, hex_field, one_of
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.presence import PresenceError, PresenceService, room_view
from signal_rooms.store import StoreError

_ROOM = {"room": hex_field(64)}

Call = Callable[[PresenceService, dict[str, Any]], dict[str, Any]]


def _handler(required: dict, optional: dict, call: Call) -> Callable:
    """Check the body, run `call` on the presence component, and word its refusals."""

    def handle(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, required, optional)
            return call(context.component("presence"), data)
        except (PresenceError, ChatError, CheckError, StoreError) as error:
            raise ServiceError(str(error)) from error

    return handle


def _typing(service: PresenceService, data: dict) -> dict:
    service.typing(data["room"], data["typing"])
    return {}


def _read(service: PresenceService, data: dict) -> dict:
    return {"moved": service.read(data["room"], data["thread"], data["hash"])}


def _settings(service: PresenceService, data: dict) -> dict:
    settings = service.update_settings(data.get("typing"), data.get("receipts"))
    return {"typing": settings.typing, "receipts": settings.receipts}


_view = _handler(_ROOM, {}, lambda service, data: room_view(service, data["room"]))
_READ = {**_ROOM, "thread": one_of("chat", "agent"), "hash": hex_field(64)}
_SWITCHES = {"typing": bool_field(), "receipts": bool_field()}

ROUTES = [
    Route("/presence/view", _view),
    Route(
        "/presence/typing",
        _handler({**_ROOM, "typing": bool_field()}, {}, _typing),
        CONSOLE_ONLY,
    ),
    Route("/presence/read", _handler(_READ, {}, _read), CONSOLE_ONLY),
    Route("/presence/settings", _handler({}, _SWITCHES, _settings), CONSOLE_ONLY),
]
