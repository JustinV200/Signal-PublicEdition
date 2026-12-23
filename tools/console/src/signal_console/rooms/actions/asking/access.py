"""`{room}/access`: what a room's asks may do on this PC, one direction per call.

Part of rooms/actions/asking. Turning off and removing never ask. Turning on, and adding a
tool outside the harmless list, does; each of those sends `was`, the `rev` it was decided on.
"""

import re
from collections.abc import Mapping
from typing import Any

from signal_console.rooms import bad_request
from signal_console.rooms.actions.asking.now import RoomNow
from signal_console.rooms.actions.asking.run import ask
from signal_console.rooms.actions.model import Action, Call, sent, unreadable
from signal_console.rooms.actions.take_back import take_back
from signal_console.rooms.checks import list_field
from signal_console.rooms.errors import daemon_error
from signal_console.rooms.power import QUIET_PICKS, read_under_lock
from signal_console.rooms.shapes import room_access

READ, SET = "/agent/access", "/agent/access/set"
MAX_PICKS, MAX_PICK_CHARS = 64, 200
BUILTINS = frozenset(
    {"Read", "Glob", "Grep", "Write", "Edit", "Shell", "WebFetch", "WebSearch", "Agent"}
)
# The daemon's own pattern for a saved pick.
PICK = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}(__[A-Za-z0-9_-]{1,64}){0,2}(__\*)?")
SHELLS, AGENTS = ("Shell", "Bash", "PowerShell"), ("Agent", "Task")
EVERY_SERVER = "mcp__*"
MAX_REV = 2**53
FORMS = ("addPicks", "removePicks", "noTools", "fullAuto", "contribute")
# field -> (the daemon's key, the dialog's title, its lines)
TURN_ONS = {
    "fullAuto": (
        "room_full_auto",
        "Turn on room full auto?",
        (
            "The room agent may use every tool on this PC without asking, including "
            "purchases, sends and deletes.",
            "Any member's agent can ask your PC to use them. New members joining doesn't "
            "turn it off.",
        ),
    ),
    "contribute": (
        "contribute",
        "Run other members' asks on this PC?",
        ("Their asks run on your PC and use your Claude plan.",),
    ),
}


def _rev(raw: Mapping[str, Any]) -> int:
    """What a turn-on sends back; without a usable one nothing is turned on."""
    rev = raw.get("rev")
    if type(rev) is not int or not 0 <= rev < MAX_REV:
        raise daemon_error()
    return rev


def _can_add(pick: str) -> bool:
    if pick in BUILTINS:
        return True
    return (
        PICK.fullmatch(pick) is not None
        and pick.startswith("mcp__")
        and pick.count("__") == 2
        and not pick.startswith("mcp__sessions")
    )


def _pick_list(body: Mapping[str, Any], name: str) -> list[str]:
    picks = list_field(body, name, None, MAX_PICKS)
    if not picks or any(len(pick) > MAX_PICK_CHARS for pick in picks):
        raise bad_request(f"{name} must hold 1 to {MAX_PICKS} names")
    return picks


def _merged(saved: list[str], added: list[str]) -> list[str]:
    merged = saved + [pick for pick in added if pick not in saved]
    if len(merged) > MAX_PICKS:
        raise bad_request(f"at most {MAX_PICKS}")
    return merged


def _tool_lines(picks: list[str]) -> tuple[str, ...]:
    """D15: the warnings first, then every tool the room would have, the strongest first."""
    lines = ["Any member's agent can ask your PC to use them."]
    if shells := [pick for pick in SHELLS if pick in picks]:
        lines.append(f"{' and '.join(shells)} can do anything you can do on this PC.")
    if agents := [pick for pick in AGENTS if pick in picks]:
        lines.append(f"{' and '.join(agents)} can start more agents on this PC.")
    if any(pick.endswith("__*") and pick != EVERY_SERVER for pick in picks):
        lines.append("A name ending in * means every tool of that server, also ones added later.")
    if EVERY_SERVER in picks:
        lines.append("mcp__* means every tool of every server.")
    first = (*SHELLS, *AGENTS)
    ordered = sorted(picks, key=lambda pick: (pick not in first, pick))
    return (*lines, "Tools: " + ", ".join(ordered))


async def _turn_on(call: Call, field: str) -> dict[str, Any]:
    key, title, lines = TURN_ONS[field]

    async def question() -> Any:
        reads = call.reads()
        now = await RoomNow.read(reads)
        raw = await reads.get(READ)
        compared = (raw["room_full_auto"], raw.get("contribute"), raw["tool_picks"])
        body = {"room": call.room, key: True, "was": _rev(raw)}
        return body, now.question(title, lines, compared=compared)

    return await ask(call, SET, question)


async def _add(call: Call, added: list[str]) -> dict[str, Any]:
    """Merge under the lock; a harmless set is written there, any other asks first."""
    async with call.service.locks.of(call.room or "", SET):
        raw = await read_under_lock(call.reads().get(READ))
        saved = raw["tool_picks"]
        merged = _merged(saved, added)
        if merged == saved:
            return raw
        if QUIET_PICKS.issuperset(merged):
            body = {"room": call.room, "tool_picks": merged, "was": _rev(raw)}
            return await call.write(SET, body)

    async def question() -> Any:
        reads = call.reads()
        now = await RoomNow.read(reads)
        fresh = await reads.get(READ)
        if not all(PICK.fullmatch(pick) for pick in fresh["tool_picks"]):
            raise daemon_error()
        picks = _merged(fresh["tool_picks"], added)
        compared = (fresh["room_full_auto"], fresh.get("contribute"), fresh["tool_picks"])
        body = {"room": call.room, "tool_picks": picks, "was": _rev(fresh)}
        shown = now.question(
            "Let this room use these tools on this PC?", _tool_lines(picks), compared=compared
        )
        return body, shown

    return await ask(call, SET, question)


async def _remove(call: Call, picks: list[str]) -> dict[str, Any]:
    async with call.service.locks.of(call.room or "", SET):
        raw = await sent(SET, call.service.client.remove_picks(call.room or "", picks))
        return raw if raw is not None else await read_under_lock(call.reads().get(READ))


async def _change(call: Call, form: str) -> dict[str, Any]:
    """The daemon's access reply after the change (or as it is, when nothing changed)."""
    value = call.body[form]
    if form == "addPicks":
        added = _pick_list(call.body, form)
        if not all(map(_can_add, added)):
            raise bad_request("That isn't a tool you can pick.")
        return await _add(call, added)
    if form == "removePicks":
        return await _remove(call, _pick_list(call.body, form))
    if form == "noTools":
        if value is not True:
            raise bad_request("noTools must be true")
        return await take_back(call, SET, {"room": call.room, "tool_picks": []})
    if value is False:
        return await take_back(call, SET, {"room": call.room, TURN_ONS[form][0]: False})
    if value is True:
        return await _turn_on(call, form)
    raise bad_request(f"{form} must be true or false")


async def _access(call: Call) -> dict[str, Any]:
    if len(call.body) != 1:
        raise bad_request(f"send exactly one of: {', '.join(FORMS)}")
    raw = await _change(call, next(iter(call.body)))
    picks = raw.get("tool_picks")
    if not isinstance(picks, list) or not isinstance(raw.get("room_full_auto"), bool):
        raise unreadable(SET)
    return {"access": room_access(raw)}


ACTION = Action("{room}/access", frozenset(FORMS), _access, ("list", "head", "agent", "settings"))
