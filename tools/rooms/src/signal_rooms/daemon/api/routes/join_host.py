"""The /join routes, host side: create a room, make and revoke codes, see requests, vote.

Creating, making or revoking a code and voting sign, so they are CONSOLE_ONLY (D11). The code
text comes back once in a reply and is stored nowhere; the recovery code is also sealed on disk
until it is saved (/admin/recovery/saved). Listing codes and requests only reads, so any caller
may use it.
"""

from dataclasses import asdict
from typing import Any

from signal_rooms.checks import int_field, one_of, text_field
from signal_rooms.daemon.api.route_types import ANY_CALLER
from signal_rooms.daemon.api.routes.join import ROOM, join_route
from signal_rooms.log.entries.fields import MODE
from signal_rooms.membership.join import (
    JoinDeps,
    create_room,
    list_codes,
    make_code,
    pending_requests,
    revoke_code,
    vote,
)
from signal_rooms.pairing import DEFAULT_EXPIRY_S

_HASH = ROOM  # a 64 hex entry hash has the same shape as a room id


def _create(deps: JoinDeps, data: dict[str, Any]) -> dict[str, Any]:
    created = asdict(create_room(deps, data["name"], data["mode"]))
    return {**created, "shown_once": ["recovery_code"]}


ROUTES = [
    join_route("/join/create", {"name": text_field(64), "mode": MODE}, _create),
    join_route(
        "/join/codes",
        {"room": ROOM},
        lambda d, a: {"codes": list_codes(d, a["room"])},
        callers=ANY_CALLER,
    ),  # fmt: skip
    join_route(
        "/join/codes/create",
        {"room": ROOM},
        lambda d, a: make_code(d, a["room"], a.get("expires_s", DEFAULT_EXPIRY_S)),
        {"expires_s": int_field(1, 86400)},
    ),
    join_route(
        "/join/codes/revoke",
        {"room": ROOM, "code_entry": _HASH},
        lambda d, a: revoke_code(d, a["room"], a["code_entry"]),
    ),
    join_route(
        "/join/requests",
        {"room": ROOM},
        lambda d, a: {"requests": pending_requests(d, a["room"])},
        callers=ANY_CALLER,
    ),  # fmt: skip
    join_route(
        "/join/vote",
        {"room": ROOM, "request": _HASH, "choice": one_of("approve", "deny", "override")},
        lambda d, a: vote(d, a["room"], a["request"], a["choice"]),
    ),
]
