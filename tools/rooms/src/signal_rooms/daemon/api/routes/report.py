"""The /report routes: our join report, the members' reports, and what we tick to share.

Ticking is consent, so `/report/opt-in` is CONSOLE_ONLY: an agent with the CLI token can't give
it. The other two only read. Every refusal becomes words.
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.checks import CheckError, check_object, hex_field
from signal_rooms.daemon.api.route_types import ANY_CALLER, CONSOLE_ONLY, Caller, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.membership.report import ReportError, ReportService
from signal_rooms.store import StoreError

_ROOM = {"room": hex_field(64)}
_OPT_IN_KEYS = ("ticked", "files", "information", "scripts")

Action = Callable[[ReportService, str, dict[str, Any]], dict[str, Any]]


def _any_value(value: object) -> None:
    """Passes anything: the service checks each opt-in value and words its refusal."""


def _route(
    path: str, action: Action, callers: frozenset[Caller], optional: tuple[str, ...] = ()
) -> Route:
    """A route that checks its body and words every refusal; `optional` keys are checked by
    the service."""

    def handler(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, _ROOM, dict.fromkeys(optional, _any_value))
            return action(context.component("report"), data["room"], data)
        except (ReportError, CheckError, StoreError) as error:
            raise ServiceError(str(error)) from error

    return Route(path, handler, callers)


def _opt_in(service: ReportService, room: str, data: dict[str, Any]) -> dict[str, Any]:
    change = {key: data[key] for key in _OPT_IN_KEYS if key in data}
    return service.save_opt_in(room, change)


ROUTES = [
    _route("/report/mine", lambda s, room, _: s.mine(room), ANY_CALLER),
    _route("/report/list", lambda s, room, _: {"reports": s.list_reports(room)}, ANY_CALLER),
    _route("/report/opt-in", _opt_in, CONSOLE_ONLY, _OPT_IN_KEYS),
]
