"""The /join/invite routes: who we can invite, invite by name, see, accept and decline cards.

Inviting and accepting or declining a card sign or start a join, so they are CONSOLE_ONLY (D11);
reading the people and the cards is open to any caller. These routes also need the invite pass
keys (the `invites` component), so they build their handler here instead of using `join_route`.
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.checks import check_object
from signal_rooms.daemon.api.route_types import ANY_CALLER, CONSOLE_ONLY, Caller, Route
from signal_rooms.daemon.api.routes.join import JOIN_ERRORS, ROOM
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import ServiceError
from signal_rooms.log.entries.fields import KEY
from signal_rooms.membership.join import (
    InviteKeys,
    JoinDeps,
    accept_invite,
    decline_invite,
    describe_cards,
    invite_people,
    invite_person,
    join_deps,
)

_INVITE = ROOM  # a 64 hex entry hash has the same shape as a room id

InviteAction = Callable[[JoinDeps, InviteKeys, dict[str, Any]], dict[str, Any]]


def _invite_route(
    path: str,
    required: dict,
    action: InviteAction,
    callers: frozenset[Caller] = CONSOLE_ONLY,
    optional: dict | None = None,
) -> Route:
    """Like `join_route`, but the action also gets the invite keys."""

    def handler(context: DaemonContext, body: dict[str, Any]) -> dict[str, Any]:
        try:
            data = check_object(body, required, optional)
            return action(join_deps(context), context.component("invites"), data)
        except JOIN_ERRORS as error:
            raise ServiceError(getattr(error, "words", "") or str(error)) from error

    return Route(path, handler, callers)


ROUTES = [
    _invite_route(
        "/join/invite/people",
        {"room": ROOM},
        lambda d, k, a: {"people": invite_people(d, a["room"])},
        ANY_CALLER,
    ),
    _invite_route(
        "/join/invite",
        {"room": ROOM, "invitee": KEY},
        lambda d, k, a: invite_person(d, k, a["room"], a["invitee"]),
    ),
    _invite_route("/join/invites", {}, lambda d, k, a: {"invites": describe_cards(d)}, ANY_CALLER),
    _invite_route(  # `inviter` only matters when two people sent a card for one invite
        "/join/invites/accept",
        {"invite": _INVITE},
        lambda d, k, a: accept_invite(d, a["invite"], a.get("inviter")),
        optional={"inviter": KEY},
    ),
    _invite_route(
        "/join/invites/decline",
        {"invite": _INVITE},
        lambda d, k, a: decline_invite(d, a["invite"], a.get("inviter")),
        optional={"inviter": KEY},
    ),
]
