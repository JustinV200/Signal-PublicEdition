"""The /sync routes: status, queue a sync, ask what we hold, and a test-only chat post.

Status, now and has only read or ask peers for what the logs already allow, so any caller may use
them. `/sync/test/post` signs a chat item, so it is CONSOLE_ONLY and also refuses unless the
test-signing gate is on (it exists for the live proof scenarios and nothing else).
"""

from typing import Any

from signal_rooms.checks import CheckError, check_object, hex_field, list_field, text_field
from signal_rooms.content import ItemError
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError

MAX_TEXT_CHARS = 16384
MAX_HASHES = 256
_ROOM = hex_field(64)


def _checked(body: dict[str, Any], required: dict, optional: dict | None = None) -> dict[str, Any]:
    try:
        return check_object(body, required, optional)
    except CheckError as error:
        raise ServiceError(str(error)) from error


def _status(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    return context.component("sync").status()


def _now(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    data = _checked(body, {}, {"room": _ROOM})
    return {"queued": context.component("sync").sync_now(data.get("room"))}


def _has(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    required = {"room": _ROOM, "hashes": list_field(hex_field(64), MAX_HASHES, 1)}
    data = _checked(body, required)
    return context.component("sync").has(data["room"], data["hashes"])


def _test_post(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    if not context.test_signing:
        raise ServiceError("test signing is off")
    data = _checked(body, {"room": _ROOM, "text": text_field(MAX_TEXT_CHARS)})
    try:
        record = context.component("sync").content.post(
            data["room"], "chat", {"text": data["text"]}
        )
    except ItemError as error:
        raise ServiceError(str(error)) from error
    return {"hash": record.hash}


ROUTES = [
    Route("/sync/status", _status),
    Route("/sync/now", _now),
    Route("/sync/has", _has),
    Route("/sync/test/post", _test_post, CONSOLE_ONLY),
]
