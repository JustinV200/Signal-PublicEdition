"""Getting into a room: the code, the invite cards and giving up (join-confirm is apart).

Part of rooms/actions/plain. A join code is in no row or log.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms.actions.model import unreadable
from signal_console.rooms.actions.one_call import Field, plain
from signal_console.rooms.actions.takes import id_value, text_of
from signal_console.rooms.shapes import join_state

MAX_CODE_CHARS = 64
OUTCOMES = ("forgotten", "left", "withdrawn")


def _joined(raw: Mapping[str, Any]) -> dict[str, Any]:
    return {"join": join_state(raw)}


def _outcome(raw: Mapping[str, Any]) -> dict[str, Any]:
    if raw.get("declined") not in OUTCOMES:
        raise unreadable("/join/decline")
    return {"outcome": raw["declined"]}


_CARD = (Field("invite", "invite", id_value), Field("inviter", "inviter", id_value))

ACTIONS = (
    plain(
        "join",
        "/join/pair",
        Field("code", "code", text_of(MAX_CODE_CHARS)),
        reply=_joined,
        changed=("list",),
    ),
    plain("{room}/join-cancel", "/join/decline", reply=_outcome, changed=("list", "head")),
    plain("invites/accept", "/join/invites/accept", *_CARD, reply=_joined, changed=("list",)),
    plain("invites/decline", "/join/invites/decline", *_CARD, changed=("list",)),
)
