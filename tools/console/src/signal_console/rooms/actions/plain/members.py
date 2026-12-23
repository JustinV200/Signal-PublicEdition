"""Who gets in: votes, join codes and invites (all signed by this PC, none needs a dialog).

Part of rooms/actions/plain.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms import is_hex
from signal_console.rooms.actions.model import unreadable
from signal_console.rooms.actions.one_call import Field, plain
from signal_console.rooms.actions.takes import choice_of, id_value, number_of
from signal_console.rooms.shapes import iso

CHOICES = ("approve", "deny", "override")
CODE_LIVES_S = (900, 3600, 86400)


def _new_code(raw: Mapping[str, Any]) -> dict[str, Any]:
    code = raw.get("code")
    if not isinstance(code, str) or not code or not is_hex(raw.get("code_entry"), 64):
        raise unreadable("/join/codes/create")
    public = raw.get("public")
    return {
        "code": code,
        "codeId": raw["code_entry"],
        "publicPart": public if isinstance(public, str) else "",
        "expiresAt": iso(raw.get("expires_at")),
    }


ACTIONS = (
    plain(
        "{room}/vote",
        "/join/vote",
        Field("request", "request", id_value),
        Field("choice", "choice", choice_of(CHOICES)),
        row=("voted", "Voted on a join request."),
        changed=("list", "head", "members"),
    ),
    plain(
        "{room}/code-create",
        "/join/codes/create",
        Field("expiresIn", "expires_s", number_of(CODE_LIVES_S)),
        reply=_new_code,
        row=("code", "Made a join code."),
        changed=("codes",),
    ),
    plain(
        "{room}/code-revoke",
        "/join/codes/revoke",
        Field("codeId", "code_entry", id_value),
        changed=("codes",),
    ),
    plain(
        "{room}/invite",
        "/join/invite",
        Field("member", "invitee", id_value),
        reply=lambda raw: {"delivered": raw.get("delivered") is True},
        changed=("members",),
    ),
)
