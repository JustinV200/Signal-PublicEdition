"""The /join routes, joiner side: pair from a code, read the summary, confirm, decline, status.

Everything that signs or starts a join is CONSOLE_ONLY (a human taps Join; D11): pair, confirm
and decline. The summary and the status only read, so any caller may use them. `join_route` is
the one place a body is checked and every refusal becomes words; join_host.py reuses it.
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.checks import CheckError, bool_field, check_object, hex_field, text_field
from signal_rooms.daemon.api.route_types import ANY_CALLER, CONSOLE_ONLY, Caller, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.identity import ProfileError
from signal_rooms.membership import EntryRefused
from signal_rooms.membership.join import (
    Confirmation,
    JoinDeps,
    JoinError,
    build_summary,
    confirm_join,
    decline_join,
    join_by_code,
    join_deps,
    join_status,
)
from signal_rooms.pairing import PairingError
from signal_rooms.store import StoreError

ROOM = hex_field(64)
_CODE = text_field(64)  # typed code text: never logged or echoed
_SUMMARY_HASH = hex_field(64)
_CONFIRM_BODY = {
    "room": ROOM,
    "summary": _SUMMARY_HASH,
    "email_consent": bool_field(),
    "trust_confirm": bool_field(),
}

# Every refusal a join action can raise; each becomes words (join_invite.py reuses the tuple).
JOIN_ERRORS = (JoinError, EntryRefused, PairingError, StoreError, ProfileError, CheckError)

Action = Callable[[JoinDeps, dict[str, Any]], dict[str, Any]]


def join_route(
    path: str,
    required: dict,
    action: Action,
    optional: dict | None = None,
    callers: frozenset[Caller] = CONSOLE_ONLY,
) -> Route:
    """A route that checks its body, runs `action` on the join deps and words every refusal."""

    def handler(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, required, optional)
            return action(join_deps(context), data)
        except JOIN_ERRORS as e:
            raise ServiceError(getattr(e, "words", "") or str(e)) from e

    return Route(path, handler, callers)


def _summary(deps: JoinDeps, data: dict[str, Any]) -> dict[str, Any]:
    status = join_status(deps, data["room"])
    if not status["log_ready"]:
        return {"ready": False, "text": status["text"]}
    return {"ready": True, "summary": build_summary(deps, data["room"])}


def _confirm(deps: JoinDeps, data: dict[str, Any]) -> dict[str, Any]:
    confirmation = Confirmation(
        data["summary"], data.get("email"), data["email_consent"], data["trust_confirm"]
    )
    return confirm_join(deps, data["room"], confirmation)


ROUTES = [
    join_route("/join/pair", {"code": _CODE}, lambda d, a: join_by_code(d, a["code"])),
    join_route("/join/summary", {"room": ROOM}, _summary, callers=ANY_CALLER),
    join_route("/join/confirm", _CONFIRM_BODY, _confirm, {"email": text_field(254)}),
    join_route("/join/decline", {"room": ROOM}, lambda d, a: decline_join(d, a["room"])),
    join_route(
        "/join/status",
        {"room": ROOM},
        lambda d, a: join_status(d, a["room"]),
        callers=ANY_CALLER,
    ),
]
