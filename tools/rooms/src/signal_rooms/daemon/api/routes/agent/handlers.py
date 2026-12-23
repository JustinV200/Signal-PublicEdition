"""The /agent handlers: check the body, call `room_agent`, turn refusals into ServiceError.

Part of daemon/api/routes/agent/.
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.agent import (
    AccessChange,
    AccessRefused,
    AgentRefused,
    RoomAgent,
    info,
    stop_asks,
)
from signal_rooms.chat import ChatError
from signal_rooms.checks import (
    MAX_SAFE_INT,
    Check,
    CheckError,
    bool_field,
    check_object,
    hex_field,
    int_field,
    list_field,
    text_field,
)
from signal_rooms.content import ItemError
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.membership.admin import AdminError
from signal_rooms.sessions_cli import SessionsError
from signal_rooms.store import StoreError

_ROOM: dict[str, Check] = {"room": hex_field(64)}
_MAX_PICKS_SENT = 256  # the agent refuses over 64, in words
_REFUSALS = (
    AgentRefused,
    AccessRefused,
    AdminError,
    ChatError,
    CheckError,
    ItemError,
    StoreError,
    OSError,
)

Handler = Callable[[DaemonContext, dict[str, Any]], dict[str, Any]]


def _handler(
    action: Callable[[RoomAgent, dict[str, Any]], dict[str, Any]],
    required: dict[str, Check],
    optional: dict[str, Check] | None = None,
) -> Handler:
    def handle(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, required, optional)
            return action(context.component("room_agent"), data)
        except SessionsError as error:  # its words can name local paths
            raise ServiceError("Couldn't reach the sessions tool.") from error
        except _REFUSALS as error:
            raise ServiceError(str(error)) from error

    return handle


def _any_text(value: object) -> str | None:
    return None if isinstance(value, str) else "must be text"


def _confirmed(value: object) -> str | None:
    return None if value is True else "must be true"


def _info_kind(value: object) -> str | None:
    return None if value in ("context", "cost") else 'must be "context" or "cost"'


def _set(agent: RoomAgent, data: dict[str, Any]) -> dict[str, Any]:
    picks = data.get("tool_picks")
    change = AccessChange(
        None if picks is None else tuple(picks),
        data.get("room_full_auto"),
        data.get("contribute"),
        data.get("was"),
    )
    return agent.set_access(data["room"], change)


ask = _handler(lambda a, d: a.ask(d["room"], d["text"]), {**_ROOM, "text": _any_text})
compact = _handler(lambda a, d: a.compact(d["room"]), _ROOM)
clear = _handler(lambda a, d: a.clear(d["room"]), {**_ROOM, "confirm": _confirmed})
access = _handler(lambda a, d: a.access(d["room"]), _ROOM)
set_access = _handler(
    _set,
    _ROOM,
    {
        "tool_picks": list_field(text_field(200), _MAX_PICKS_SENT),
        "room_full_auto": bool_field(),
        "contribute": bool_field(),
        "was": int_field(0, MAX_SAFE_INT),
    },
)
tools = _handler(lambda a, d: a.tools(), {})
status = _handler(lambda a, d: a.status(d["room"]), _ROOM)
stop = _handler(lambda a, d: stop_asks(a, d["room"], d.get("ask")), _ROOM, {"ask": hex_field(64)})
what = {**_ROOM, "what": _info_kind}
info_text = _handler(lambda a, d: info(a, d["room"], d["what"]), what)
