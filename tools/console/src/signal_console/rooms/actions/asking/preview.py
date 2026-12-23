"""The daemon's preview of an action: whether it is allowed, and what else it would change.

Part of rooms/actions/asking. The daemon's own line for an action can start with a member's
name, so it is compared and not shown; its side-effect lines are shown as other people's text.
"""

import re
from collections.abc import Mapping
from typing import Any

from signal_console.rooms import error_for
from signal_console.rooms.errors import daemon_error, with_code
from signal_console.rooms.power import said
from signal_console.rooms.reads import RoomReads

PREFIX = "This also changes: "
_MORE = re.compile(r"And (\d{1,6}) more changes?\.")
SHOWN_EFFECTS, EFFECT_CUT = 2, 120
# The ops whose first preview line says what the action does, with the member's name first.
_NAMED_FIRST = frozenset({"kick", "promote", "demote"})
_OWN_FIRST = frozenset({"end", "mode_change"})


def allowed_preview(path: str, reply: Mapping[str, Any]) -> tuple[str, tuple[str, ...]]:
    """The preview's title and lines.

    Raises:
        RoomsError: The daemon's refusal when `allowed` is False; `daemon_error` for a reply
            that doesn't plainly allow it.
    """
    allowed, title, lines = reply.get("allowed"), reply.get("title"), reply.get("lines")
    if allowed is False:
        error = error_for(path, 400, str(reply.get("reason") or ""))
        raise with_code(error, reply.get("code"))
    is_whole = isinstance(lines, list) and all(isinstance(text, str) for text in lines)
    if allowed is not True or not isinstance(title, str) or not is_whole:
        raise daemon_error()
    return title, tuple(lines)


def also_lines(effects: tuple[str, ...]) -> tuple[str, ...]:
    """Up to two side effects, labelled, and how many more there are."""
    more = 0
    if effects and (counted := _MORE.fullmatch(effects[-1])):
        effects, more = effects[:-1], int(counted[1])
    shown = tuple(
        said("Also changes", text.removeprefix(PREFIX), EFFECT_CUT)
        for text in effects[:SHOWN_EFFECTS]
    )
    rest = len(effects[SHOWN_EFFECTS:]) + more
    return (*shown, f"and {rest} more change{'s' if rest > 1 else ''}") if rest else shown


async def admin_preview(
    reads: RoomReads, op: str, fields: Mapping[str, Any]
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[Any, ...]]:
    """`/admin/preview` of one op: `(own, also, compared)`.

    `own` is the action's own line (none for most ops), `also` the labelled side-effect lines
    for the dialog, and `compared` the daemon's title and lines as they came.

    Raises:
        RoomsError: As `allowed_preview`, or the read's.
    """
    reply = await reads.get("/admin/preview", op=op, fields=fields)
    title, lines = allowed_preview("/admin/preview", reply)
    has_own = bool(lines) and (
        op in _NAMED_FIRST or (op in _OWN_FIRST and not lines[0].startswith(PREFIX))
    )
    own = lines[:1] if has_own else ()
    return own, also_lines(lines[len(own) :]), (title, lines)
