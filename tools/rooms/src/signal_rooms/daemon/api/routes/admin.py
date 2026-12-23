"""The /admin routes: run a room (kick, roles, settings, end, transfer, leave) and read its log.

Every route that signs is CONSOLE_ONLY (the CLI token reaches them only through the test-signing
gate). `/admin/test/sign` signs anything without the trial replay so the live proof can forge
an entry; it also refuses unless the gate is on. `/admin/log`, `/admin/view`,
`/admin/preview` and `/admin/opt_in/summary` only read, so any caller may use them.
"""

import logging
from collections.abc import Callable
from typing import Any

from signal_rooms.checks import (
    CheckError,
    any_object,
    bool_field,
    check_object,
    hex_field,
    int_field,
    list_field,
    one_of,
    text_field,
)
from signal_rooms.daemon.api.route_types import ANY_CALLER, CONSOLE_ONLY, Caller, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.log.entries.fields import ANY, GRANT, MODE, POWER
from signal_rooms.membership import admin
from signal_rooms.membership.admin import AdminDeps, AdminError, RotateRequest
from signal_rooms.membership.admin.read import DEFAULT_LIMIT, MAX_LIMIT
from signal_rooms.membership.join import JoinError, build_summary, join_deps, names_from_log
from signal_rooms.store import StoreError

log = logging.getLogger(__name__)
_HOLDS_ROOMS = ("files", "room_agent")  # components that keep something per room
_ROOM = hex_field(64)
_KEY = hex_field(64)
_CODE = text_field(64)  # a recovery code; typed text, so never logged or echoed
_MEMBER_BODY = {"room": _ROOM, "member": _KEY}
_RECOVERY_BODY = {"room": _ROOM, "stay_manager": bool_field()}
_RECOVERY_OPTIONAL = {"recovery_code": _CODE}

Action = Callable[[AdminDeps, dict[str, Any]], dict[str, Any]]
ContextAction = Callable[[DaemonContext, dict[str, Any]], dict[str, Any]]


def _context_route(
    path: str,
    required: dict,
    action: ContextAction,
    optional: dict | None = None,
    callers: frozenset[Caller] = CONSOLE_ONLY,
) -> Route:
    """A route that checks its body, runs `action` and turns refusals into ServiceError."""

    def handler(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, required, optional)
            return action(context, data)
        except (AdminError, JoinError, CheckError, StoreError) as error:
            raise ServiceError(str(error)) from error

    return Route(path, handler, callers)


def _route(
    path: str,
    required: dict,
    action: Action,
    optional: dict | None = None,
    callers: frozenset[Caller] = CONSOLE_ONLY,
) -> Route:
    """Like `_context_route`, for an action that only needs the admin deps."""
    return _context_route(
        path, required, lambda c, a: action(admin.admin_deps(c), a), optional, callers
    )


def _test_sign(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
    """Sign `op` with no rules check (the forged-entry step of the live proof); gate required."""
    if not context.test_signing:
        raise ServiceError("test signing is off")
    required = {"room": _ROOM, "op": text_field(40), "fields": any_object()}
    try:
        data = check_object(body, required)
        deps = admin.admin_deps(context)
        return admin.sign_entry(deps, data["room"], data["op"], data["fields"], precheck=False)
    except (AdminError, CheckError, StoreError) as error:
        raise ServiceError(str(error)) from error


def _log(deps: AdminDeps, data: dict[str, Any]) -> dict[str, Any]:
    limit, offset = data.get("limit", DEFAULT_LIMIT), data.get("offset", 0)
    return admin.log_page(deps, data["room"], limit, offset)


def _opt_in(context: DaemonContext, data: dict[str, Any]) -> dict[str, Any]:
    """Opt in to the room's mode, judged against a fresh summary (join's builder)."""
    join = join_deps(context)
    return admin.opt_in(
        admin.admin_deps(context),
        data["room"],
        data["summary"],
        data["trust_confirm"],
        lambda room: build_summary(join, room),
    )


def _rotate(deps: AdminDeps, data: dict[str, Any]) -> dict[str, Any]:
    request = RotateRequest(
        data["recovery_code"], data["new_key"], data["parent"], data.get("last_item")
    )
    return admin.rotate_owner_key(deps, data["room"], request)


def _forget(context: DaemonContext, data: dict[str, Any]) -> dict[str, Any]:
    """Forget the room, with the workers that hold something of it letting go."""

    def release(room_id: str) -> None:
        for name in _HOLDS_ROOMS:
            part = context.components.get(name)
            try:
                if part is not None:
                    part.forget_room(room_id)
            except Exception:  # the room is off the list already; finish the forget
                log.exception("admin: %s didn't let go of room %s", name, room_id[:8])

    deps = admin.admin_deps(context)
    return admin.forget_room(deps, data["room"], data["delete_copy"], release)


def _view(context: DaemonContext, data: dict[str, Any]) -> dict[str, Any]:
    deps = admin.admin_deps(context)
    return admin.room_view(deps, data["room"], names_from_log(admin.open_room(deps, data["room"])))


def _preview(context: DaemonContext, data: dict[str, Any]) -> dict[str, Any]:
    deps = admin.admin_deps(context)
    names = names_from_log(admin.open_room(deps, data["room"]))
    return admin.preview(deps, data["room"], data["op"], data["fields"], names)


ROUTES = [
    _route("/admin/kick", _MEMBER_BODY, lambda d, a: admin.kick(d, a["room"], a["member"])),
    _route(
        "/admin/reinstate", _MEMBER_BODY, lambda d, a: admin.reinstate(d, a["room"], a["member"])
    ),
    _route("/admin/promote", _MEMBER_BODY, lambda d, a: admin.promote(d, a["room"], a["member"])),
    _route("/admin/demote", _MEMBER_BODY, lambda d, a: admin.demote(d, a["room"], a["member"])),
    _route(
        "/admin/grant",
        {**_MEMBER_BODY, "grant": GRANT, "on": bool_field()},
        lambda d, a: admin.set_grant(d, a["room"], a["member"], a["grant"], a["on"]),
    ),
    _route(
        "/admin/powers",
        {**_MEMBER_BODY, "powers": list_field(POWER, 3, unique=True)},
        lambda d, a: admin.set_powers(d, a["room"], a["member"], a["powers"]),
    ),
    _route(
        "/admin/setting",
        {"room": _ROOM, "key": one_of("name", "model", "payer"), "value": ANY},
        lambda d, a: admin.change_setting(d, a["room"], a["key"], a["value"]),
    ),
    _route("/admin/end", {"room": _ROOM}, lambda d, a: admin.end_room(d, a["room"])),
    _route(
        "/admin/transfer",
        {**_RECOVERY_BODY, "to": _KEY},
        lambda d, a: admin.transfer(
            d, a["room"], a["to"], a["stay_manager"], a.get("recovery_code")
        ),
        _RECOVERY_OPTIONAL,
    ),
    _route(
        "/admin/step_down",
        _RECOVERY_BODY,
        lambda d, a: admin.step_down(d, a["room"], a["stay_manager"], a.get("recovery_code")),
        _RECOVERY_OPTIONAL,
    ),
    _route(
        "/admin/leave",
        {"room": _ROOM, "delete_copy": bool_field()},
        lambda d, a: admin.leave_room(d, a["room"], a["delete_copy"], a.get("recovery_code")),
        _RECOVERY_OPTIONAL,
    ),
    _context_route("/admin/forget", {"room": _ROOM, "delete_copy": bool_field()}, _forget),
    _route(
        "/admin/rotate",
        {"room": _ROOM, "recovery_code": _CODE, "new_key": _KEY, "parent": _KEY},
        _rotate,
        {"last_item": _KEY},
    ),
    _route(
        "/admin/mode",
        {"room": _ROOM, "mode": MODE},
        lambda d, a: admin.change_mode(d, a["room"], a["mode"]),
    ),
    _context_route(
        "/admin/opt_in",
        {"room": _ROOM, "summary": _KEY, "trust_confirm": bool_field()},
        _opt_in,
    ),
    _context_route(
        "/admin/opt_in/summary",
        {"room": _ROOM},
        lambda c, a: build_summary(join_deps(c), a["room"]),
        callers=ANY_CALLER,
    ),
    _context_route("/admin/view", {"room": _ROOM}, _view, callers=ANY_CALLER),
    _context_route(
        "/admin/preview",
        {"room": _ROOM, "op": text_field(40), "fields": any_object()},
        _preview,
        callers=ANY_CALLER,
    ),
    _route("/admin/recovery/code", {"room": _ROOM}, lambda d, a: admin.waiting_code(d, a["room"])),
    _route(
        "/admin/recovery/saved",
        {"room": _ROOM, "key": _KEY},
        lambda d, a: admin.forget_code(d, a["room"], a["key"]),
    ),
    Route("/admin/test/sign", _test_sign, CONSOLE_ONLY),
    _route(
        "/admin/log",
        {"room": _ROOM},
        _log,
        {"limit": int_field(1, MAX_LIMIT), "offset": int_field(0)},
        callers=ANY_CALLER,
    ),
]
