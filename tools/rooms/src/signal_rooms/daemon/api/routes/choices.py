"""The /choices routes: tell a person which of a room's choices were switched off.

Reading is open to any caller; marking the notice as seen is console only.

- `/choices/notice` `{room}`
- `/choices/notice/seen` `{room, id}`
Both answer `{"reset": null | {id, why, dropped, text}}` (shapes in `choices/README.md`).
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.checks import Check, CheckError, check_object, hex_field, int_field
from signal_rooms.choices import agreed, mark_seen, read_notice
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.store import StoreError, get_room

_ROOM: dict[str, Check] = {"room": hex_field(64)}
_SEEN: dict[str, Check] = {**_ROOM, "id": int_field(0, 2**53 - 1)}


def _run(
    context: DaemonContext,
    body: dict[str, Any],
    required: dict[str, Check],
    action: Callable[[dict[str, Any]], None] = lambda data: None,
) -> dict[str, Any]:
    """Check the body and room, run `action`, then answer with the notice as it stands."""
    try:
        data = check_object(body, required)
        if get_room(context.state_dir, data["room"]) is None:
            raise ServiceError(f"no room {data['room']}")
        action(data)
        with agreed(context.components.get("sync"), data["room"]) as agreement:
            return {"reset": read_notice(context.state_dir, data["room"], agreement)}
    except (CheckError, StoreError) as error:
        raise ServiceError(str(error)) from error


def _notice(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    return _run(context, body, _ROOM)


def _seen(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    def action(data: dict[str, Any]) -> None:
        mark_seen(context.state_dir, data["room"], data["id"])

    return _run(context, body, _SEEN, action)


ROUTES = [
    Route("/choices/notice", _notice),
    Route("/choices/notice/seen", _seen, CONSOLE_ONLY),
]
