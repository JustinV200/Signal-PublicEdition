"""The /dm routes: direct messages. All are CONSOLE_ONLY, so no agent or CLI token reaches one.

Reading and writing a direct message's chat uses the /chat, /presence and /files routes with its
room id (see daemon/api/dm_gate.py).
"""

import logging
from collections.abc import Callable
from typing import Any

from signal_rooms.checks import Check, CheckError, bool_field, check_object, hex_field
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import SAVE_FAILED, ServiceError
from signal_rooms.dm import block_person, end_dm, list_dms, open_dm, set_folder
from signal_rooms.log.entries.fields import KEY
from signal_rooms.membership.admin import AdminError
from signal_rooms.membership.join import JoinDeps, JoinError, join_deps
from signal_rooms.store import StoreError

log = logging.getLogger(__name__)
_ROOM = hex_field(64)

Action = Callable[[JoinDeps, dict[str, Any]], dict[str, Any]]


def _route(path: str, required: dict[str, Check], action: Action) -> Route:
    """A console route that checks its body, runs `action` and words the refusals."""

    def handle(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, required)
            return action(join_deps(context), data)
        except (JoinError, AdminError, CheckError, StoreError) as error:
            raise ServiceError(str(error)) from error
        except OSError as error:  # its text holds local paths: log it, don't send it
            log.warning("dm: %s", error)
            raise ServiceError(SAVE_FAILED) from error

    return Route(path, handle, CONSOLE_ONLY)


ROUTES = [
    _route("/dm/open", {"member": KEY}, lambda d, a: open_dm(d, a["member"])),
    _route("/dm/list", {}, lambda d, a: list_dms(d)),
    _route(
        "/dm/mode",
        {"room": _ROOM, "folder": bool_field()},
        lambda d, a: set_folder(d, a["room"], a["folder"]),
    ),
    _route(
        "/dm/end",
        {"room": _ROOM, "block": bool_field()},
        lambda d, a: end_dm(d, a["room"], a["block"]),
    ),
    _route(
        "/dm/block",
        {"member": KEY, "on": bool_field()},
        lambda d, a: block_person(d, a["member"], a["on"]),
    ),
]
