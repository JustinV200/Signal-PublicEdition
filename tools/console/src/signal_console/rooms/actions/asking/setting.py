"""`{room}/setting`: the room's name, model, or who pays for asks.

Part of rooms/actions/asking. A payer comes with `was`, the one the page was looking at, so a
stale window changes nothing.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms import RoomsError, bad_request, text_field
from signal_console.rooms.actions.also import also_of
from signal_console.rooms.actions.asking.now import RoomNow
from signal_console.rooms.actions.asking.preview import admin_preview
from signal_console.rooms.actions.asking.run import ask, send_quietly
from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.checks import choice_field
from signal_console.rooms.errors import daemon_error
from signal_console.rooms.power import said
from signal_console.rooms.shapes import payer, payer_to_daemon

PATH = "/admin/setting"
MAX_CHARS = 64
TITLES = {
    "name": "Rename this room?",
    "model": "Change this room's model?",
    "payer": "Change who pays for asks here?",
}
RUNS_ON = {
    "asker": "each asker's own PC",
    "owner": "the owner's PC",
    "member": "one member's PC",
}
STALE_WORDS = "The room changed since you checked. Check again."


def _payer_of(body: Mapping[str, Any], name: str) -> dict[str, Any]:
    """The page's Payer, only if every part of it is right."""
    value = body.get(name)
    if not isinstance(value, dict) or payer(payer_to_daemon(value)) != value:
        raise bad_request(f"{name} must be a payer")
    return value


def _new_value(body: Mapping[str, Any], key: str) -> Any:
    """The value as the daemon takes it. A model can't be set back to none: it takes text only."""
    if key == "payer":
        return payer_to_daemon(_payer_of(body, "value"))
    return text_field(body, "value", MAX_CHARS)


def _check_was(now: RoomNow, was: dict[str, Any] | None) -> None:
    """Raise unless the room's payer is still the one the page showed."""
    raw = now.view["settings"].get("payer")
    current = None if raw is None else payer(raw)
    if raw is not None and current is None:
        raise daemon_error()
    if current != was:
        raise RoomsError(409, "changed_meanwhile", STALE_WORDS)


def _payer_lines(now: RoomNow, value: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """Our lines and the named ones, each key before the name that goes with it."""
    fixed = _who_runs(value)
    theirs = []
    if value["member"] is not None:
        fixed.append(now.key_line(value["member"]))
        theirs.append(now.member_line(value["member"]))
    for field, label in (("include", "Include"), ("exclude", "Exclude")):
        theirs += [now.member_line(key, f"{label} {now.short_key(key)}") for key in value[field]]
    return fixed, theirs


def _who_runs(value: Mapping[str, Any]) -> list[str]:
    """Whose PCs asks run on. With `asker` the two lists change that (agent/rules/payer)."""
    if value["runs_on"] != "asker" or not (value["include"] or value["exclude"]):
        return [f"Asks will run on {RUNS_ON[value['runs_on']]}."]
    lines = []
    if value["include"]:
        lines.append("Asks will run only on the PCs of the members included below.")
    if value["exclude"]:
        lines.append("Asks by the members excluded below run on other members' PCs.")
    return lines


def _lines(now: RoomNow, key: str, value: Any) -> tuple[list[str], list[str]]:
    if key == "payer":
        return _payer_lines(now, value)
    if key == "name":
        return ["It gets the new name below."], [said("New name", value)]
    return ["It gets the new model below."], [said("New model", value)]


async def _setting(call: Call) -> dict[str, Any]:
    key = choice_field(call.body, "key", TITLES)
    if ("was" in call.body) != (key == "payer"):
        raise bad_request("was goes with payer, and only with it")
    value = _new_value(call.body, key)
    was = None
    if key == "payer" and call.body["was"] is not None:
        was = _payer_of(call.body, "was")
    body = {"room": call.room, "key": key, "value": value}

    async def look() -> RoomNow:
        now = await RoomNow.read(call.reads())
        if key == "payer":
            _check_was(now, was)
        return now

    async def question() -> Any:
        now = await look()
        fields = {"key": key, "value": value}
        _, also, compared = await admin_preview(call.reads(), "setting", fields)
        fixed, theirs = _lines(now, key, value)
        current = now.view["settings"].get(key)
        shown = now.question(TITLES[key], tuple(fixed), (*theirs, *also), (current, *compared))
        return body, shown

    await look()
    reply = await send_quietly(call, PATH, body, f"Changed the room's {key}.")
    return also_of(PATH, reply if reply is not None else await ask(call, PATH, question))


ACTION = Action(
    "{room}/setting",
    frozenset({"key", "value", "was"}),
    _setting,
    ("list", "head", "settings", "agent"),
)
