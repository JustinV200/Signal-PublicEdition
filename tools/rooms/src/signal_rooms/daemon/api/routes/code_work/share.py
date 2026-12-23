"""The /code/share routes: ask to share a file, and let the owner look and answer.

Asking and listing are open to any caller; reading the frozen copy, answering and choosing the
setting are console only, so an agent can't say yes to itself. Names in replies come from repo
files and agent labels: the CLI frames them as data.
"""

import logging
from collections.abc import Callable
from typing import Any

from signal_rooms.checks import (
    Check,
    CheckError,
    bool_field,
    check_object,
    hex_field,
    int_field,
    one_of,
    text_field,
)
from signal_rooms.choices import ChoiceRefused
from signal_rooms.code.share import MAX_SHARE_BYTES, ShareError, ShareService
from signal_rooms.daemon.api.route_types import ANY_CALLER, CONSOLE_ONLY, Caller, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import SAVE_FAILED, ServiceError
from signal_rooms.store import StoreError, get_room

log = logging.getLogger(__name__)

MAX_PATH_CHARS = 4096
MAX_CHUNK_BYTES = 512 * 1024
_ROOM: dict[str, Check] = {"room": hex_field(64)}
_ID = hex_field(32)


def _is_path(value: object) -> str | None:
    """Any short text; `locate` judges the path."""
    ok = isinstance(value, str) and len(value) <= MAX_PATH_CHARS
    return None if ok else "must be a path"


def _route(
    path: str,
    required: dict[str, Check],
    action: Callable[[ShareService, dict[str, Any]], dict[str, Any]],
    callers: frozenset[Caller] = CONSOLE_ONLY,
    optional: dict[str, Check] | None = None,
) -> Route:
    """A route that checks its body and room, runs `action` and words every refusal."""

    def handler(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, {**_ROOM, **required}, optional)
            if get_room(context.state_dir, data["room"]) is None:
                raise ServiceError(f"no room {data['room']}")
            return action(context.component("share"), data)
        except (ShareError, CheckError, ChoiceRefused, StoreError) as error:
            raise ServiceError(str(error)) from error
        except OSError as error:  # its text holds local paths: log it, don't send it
            log.warning("share: %s", error)
            raise ServiceError(SAVE_FAILED) from error

    return Route(path, handler, callers)


ROUTES = [
    _route(
        "/code/share",
        {"path": _is_path, "agent": text_field(80)},
        lambda s, a: s.share(a["room"], a["path"], a["agent"]),
        ANY_CALLER,
    ),
    _route("/code/share/pending", {}, lambda s, a: s.pending(a["room"]), ANY_CALLER),
    _route(
        "/code/share/content",
        {
            "id": _ID,
            "offset": int_field(0, MAX_SHARE_BYTES),
            "length": int_field(1, MAX_CHUNK_BYTES),
        },
        lambda s, a: s.content(a["room"], a["id"], a["offset"], a["length"]),
    ),
    _route(
        "/code/share/answer",
        {"id": _ID, "allow": bool_field()},
        lambda s, a: s.answer(a["room"], a["id"], a["allow"], a.get("sha256")),
        optional={"sha256": hex_field(64)},
    ),
    _route(
        "/code/share/setting",
        {},
        lambda s, a: s.setting(a["room"], a.get("file_sharing")),
        optional={"file_sharing": one_of("on", "ask", "off")},
    ),
]
