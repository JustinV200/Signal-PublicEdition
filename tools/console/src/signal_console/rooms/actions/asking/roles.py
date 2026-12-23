"""Reinstate, powers and grants: a dialog only when the daemon's preview asks for one.

Part of rooms/actions/asking. Revoking a grant and leaving a manager with no powers only take
away, so they read nothing and never ask.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms import RoomsError
from signal_console.rooms.actions.also import also_of
from signal_console.rooms.actions.asking.admin import PEOPLE_PARTS
from signal_console.rooms.actions.asking.now import RoomNow
from signal_console.rooms.actions.asking.preview import admin_preview
from signal_console.rooms.actions.asking.run import ask, send_quietly, take_away
from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.actions.takes import id_value
from signal_console.rooms.checks import list_field
from signal_console.rooms.power import Denied

# In the order they are written and shown.
POWERS = {
    "invite": "invite people",
    "shared_files": "manage shared files",
    "clear": "clear the room's agent thread",
}
GRANTS = {
    "invite": "invite people",
    "approve_joins": "approve joins",
    "settings": "change room settings",
    "shared_files": "manage shared files",
}
PARTLY_WORDS = "Not allowed on this PC's desktop. The permissions listed as saved did change."


async def _reinstate(call: Call) -> dict[str, Any]:
    member = id_value(call.body, "member")
    path, body = "/admin/reinstate", {"room": call.room, "member": member}

    async def question() -> Any:
        reads = call.reads()
        now = await RoomNow.read(reads)
        key = now.key_line(member)
        _, also, compared = await admin_preview(reads, "reinstate", {"member": member})
        shown = now.question(
            "Let this member back into the room?",
            (key, "They can take part in the room again."),
            (now.member_line(member), *also),
            compared,
        )
        return body, shown

    reply = await send_quietly(call, path, body, "Let a member back in.")
    return also_of(path, reply if reply is not None else await ask(call, path, question))


async def _powers(call: Call) -> dict[str, Any]:
    member = id_value(call.body, "member")
    powers = list_field(call.body, "powers", POWERS, len(POWERS))
    path, body = "/admin/powers", {"room": call.room, "member": member, "powers": powers}
    row = "Changed a manager's powers."
    if not powers:
        return also_of(path, await take_away(call, path, body, row))

    async def question() -> Any:
        reads = call.reads()
        now = await RoomNow.read(reads)
        key = now.key_line(member)
        fields = {"member": member, "powers": powers}
        _, also, compared = await admin_preview(reads, "manager_powers", fields)
        may = ", ".join(words for name, words in POWERS.items() if name in powers)
        shown = now.question(
            "Change what this manager can do?",
            (key, f"They may then: {may}."),
            (now.member_line(member), *also),
            (now.member(member).get("powers"), *compared),
        )
        return body, shown

    async with call.service.locks.of(body["room"], path):  # so a later `[]` lands after this
        reply = await send_quietly(call, path, body, row)
    return also_of(path, reply if reply is not None else await ask(call, path, question))


async def _set_grant(call: Call, body: Mapping[str, Any]) -> dict[str, Any]:
    """One grant given (perhaps after a dialog) or revoked (never one)."""
    path, row = "/admin/grant", "Changed a member's permissions."
    if not body["on"]:
        return await take_away(call, path, body, row)
    member, grant = body["member"], body["grant"]

    async def question() -> Any:
        reads = call.reads()
        now = await RoomNow.read(reads)
        key = now.key_line(member)
        fields = {"member": member, "grant": grant}
        _, also, compared = await admin_preview(reads, "grant", fields)
        shown = now.question(
            "Give this member a permission?",
            (key, f"They get this permission: {GRANTS[grant]}."),
            (now.member_line(member), *also),
            compared,
        )
        return body, shown

    reply = await send_quietly(call, path, body, row)
    return reply if reply is not None else await ask(call, path, question)


async def _grants(call: Call) -> dict[str, Any]:
    """One /admin/grant per difference, removals first, stopping at the first that fails.

    A refusal or a Deny says which were saved, and what else they changed.
    """
    member = id_value(call.body, "member")
    wanted = list_field(call.body, "grants", GRANTS, len(GRANTS))
    held = (await RoomNow.read(call.reads())).member(member).get("grants", [])
    changes = [(name, False) for name in GRANTS if name in held and name not in wanted]
    changes += [(name, True) for name in GRANTS if name in wanted and name not in held]
    saved: list[str] = []
    also: list[str] | None = []
    for grant, on in changes:
        body = {"room": call.room, "member": member, "grant": grant, "on": on}
        try:
            reply = await _set_grant(call, body)
        except RoomsError as error:
            error.extra.update(saved=saved, also=also)
            raise
        except Denied as denied:
            if not saved:
                raise
            return {**denied.body(), "words": PARTLY_WORDS, "saved": saved, "also": also}
        saved.append(grant)
        lines = also_of("/admin/grant", reply)["also"]
        also = None if also is None or lines is None else [*also, *lines]
    return {"also": also}


ACTIONS: tuple[Action, ...] = (
    Action("{room}/reinstate", frozenset({"member"}), _reinstate, PEOPLE_PARTS),
    Action("{room}/powers", frozenset({"member", "powers"}), _powers, PEOPLE_PARTS),
    Action("{room}/grants", frozenset({"member", "grants"}), _grants, PEOPLE_PARTS),
)
