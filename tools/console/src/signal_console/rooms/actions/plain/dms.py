"""Direct messages: start or accept one, its folder, ending it, and blocking a person.

Part of rooms/actions/plain. The daemon owns every rule; each route sends one request for one
press. No route here adds an activity row: agents read those.
"""

from typing import Any

from signal_console.rooms import RoomsError, flag_field, hex_field, is_hex
from signal_console.rooms.actions.model import Action, Call, unreadable

OPEN_FIRST_WORDS = (
    "You have an open direct message with them. Block them from there, under Settings."
)
UNCHECKED_WORDS = "Couldn't check your direct messages, so nobody was blocked. Try again."


async def _open(call: Call) -> dict[str, Any]:
    reply = await call.write("/dm/open", {"member": hex_field(call.body, "member")})
    if not is_hex(reply.get("room"), 64) or reply.get("state") not in ("waiting", "open"):
        raise unreadable("/dm/open")
    return {"room": reply["room"], "state": reply["state"]}


async def _flags(call: Call, path: str, body: dict[str, Any], keys: tuple[str, ...]) -> dict:
    """One write whose reply is the booleans `keys`."""
    reply = await call.write(path, body)
    if any(type(reply.get(key)) is not bool for key in keys):
        raise unreadable(path)
    return {key: reply[key] for key in keys}


async def _mode(call: Call) -> dict[str, Any]:
    body = {"room": call.room, "folder": flag_field(call.body, "folder")}
    return await _flags(call, "/dm/mode", body, ("folder", "you", "them"))


async def _end(call: Call) -> dict[str, Any]:
    body = {"room": call.room, "block": flag_field(call.body, "block")}
    return await _flags(call, "/dm/end", body, ("ended", "blocked"))


async def _refuse_if_open(call: Call, member: str) -> None:
    """/dm/block alone leaves an open direct message and its folder running, so blocking
    someone you have one with goes through `dm-end` (contract Amendment 63).

    Raises:
        RoomsError: There is an open one, or the list can't be read.
    """
    try:
        rows = (await call.reads().get("/dm/list"))["dms"]
    except RoomsError:
        raise RoomsError(409, "refused", UNCHECKED_WORDS) from None
    if any(row["person"] == member and row["state"] == "open" for row in rows):
        raise RoomsError(409, "refused", OPEN_FIRST_WORDS)


async def _block(call: Call) -> dict[str, Any]:
    member, on = hex_field(call.body, "member"), flag_field(call.body, "on")
    if on:  # unblocking is safe whatever is open
        await _refuse_if_open(call, member)
    return await _flags(call, "/dm/block", {"member": member, "on": on}, ("blocked",))


ACTIONS = (
    Action("dm", frozenset({"member"}), _open, ("list",)),
    Action("{room}/dm-mode", frozenset({"folder"}), _mode, ("list", "head", "files")),
    Action("{room}/dm-end", frozenset({"block"}), _end, ("list", "head")),
    Action("dm-block", frozenset({"member", "on"}), _block, ("list",)),
)
