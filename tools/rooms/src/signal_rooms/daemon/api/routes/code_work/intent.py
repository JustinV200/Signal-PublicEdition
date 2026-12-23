"""The /code/intent routes: an agent says what it is about to work on, and later that it stopped.

Any caller may use them, though each start or end signs one `intent` item: the user's agents hold
only the CLI token, and spec 7.9a has them announce by themselves, as with `/code/share`. The
item has one fixed shape and never names a path the sharing rules hide. The reply holds other
members' names and task text: the reader frames it as data.
"""

import logging
from collections.abc import Callable
from typing import Any

from signal_rooms.announce import AnnounceError, Deps, end_intents, start_intents
from signal_rooms.checks import Check, CheckError, check_object, hex_field, list_field, text_field
from signal_rooms.daemon.api.route_types import Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import SAVE_FAILED, ServiceError
from signal_rooms.store import StoreError

log = logging.getLogger(__name__)

_START: dict[str, Check] = {
    "path": text_field(1000),
    "paths": list_field(text_field(400), 64, min_items=1),
    "task": text_field(200),
}
_END: dict[str, Check] = {"intents": list_field(hex_field(64), 16, min_items=1)}


def _route(
    path: str, required: dict[str, Check], action: Callable[[Deps, dict[str, Any]], dict]
) -> Route:
    """A route that checks its body, runs `action` and words every refusal."""

    def handler(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, required)
            deps = Deps(
                context.component("sync"),
                context.component("room_content"),
                context.state_dir,
                context.identity.identity_public_key,
            )
            return action(deps, data)
        except (AnnounceError, CheckError, StoreError) as error:
            raise ServiceError(str(error)) from error
        except OSError as error:  # its text holds local paths: log it, don't send it
            log.warning("intent: %s", error)
            raise ServiceError(SAVE_FAILED) from error

    return Route(path, handler)


ROUTES = [
    _route(
        "/code/intent/start",
        _START,
        lambda d, a: {"intents": start_intents(d, a["path"], a["paths"], a["task"])},
    ),
    _route("/code/intent/end", _END, lambda d, a: end_intents(d, a["intents"])),
]
