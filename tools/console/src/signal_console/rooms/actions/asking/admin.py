"""The actions that always ask: kick, promote, demote, end and mode.

Part of rooms/actions/asking.
"""

from typing import Any

from signal_console.rooms.actions.also import also_of
from signal_console.rooms.actions.asking.now import RoomNow
from signal_console.rooms.actions.asking.preview import admin_preview
from signal_console.rooms.actions.asking.run import ask
from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.actions.takes import id_value
from signal_console.rooms.checks import choice_field

PEOPLE_PARTS = ("list", "head", "members")
MODE_NAMES = {
    "full_trust": "Full trust",
    "secure": "Secure",
    "read_only_agent": "Read-only agent",
    "chat_only": "Chat only",
}
# op -> (title, what it does)
ABOUT_MEMBER = {
    "kick": (
        "Kick this member?",
        "They keep their old copy but get nothing new. Their copy can't be wiped.",
    ),
    "promote": ("Make this member a manager?", "They become a manager."),
    "demote": ("Make this manager a plain member?", "They become a plain member."),
}


def _about_member(op: str) -> Action:
    path = f"/admin/{op}"
    title, effect = ABOUT_MEMBER[op]

    async def run(call: Call) -> dict[str, Any]:
        member = id_value(call.body, "member")

        async def question() -> Any:
            reads = call.reads()
            now = await RoomNow.read(reads)
            key = now.key_line(member)
            _, also, compared = await admin_preview(reads, op, {"member": member})
            shown = now.question(title, (key, effect), (now.member_line(member), *also), compared)
            return {"room": call.room, "member": member}, shown

        return also_of(path, await ask(call, path, question))

    return Action("{room}/" + op, frozenset({"member"}), run, PEOPLE_PARTS)


async def _end(call: Call) -> dict[str, Any]:
    async def question() -> Any:
        reads = call.reads()
        now = await RoomNow.read(reads)
        own, also, compared = await admin_preview(reads, "end", {})
        return {"room": call.room}, now.question("End the room?", own, also, compared)

    return also_of("/admin/end", await ask(call, "/admin/end", question))


async def _mode(call: Call) -> dict[str, Any]:
    mode = choice_field(call.body, "mode", MODE_NAMES)

    async def question() -> Any:
        reads = call.reads()
        now = await RoomNow.read(reads)
        old = MODE_NAMES.get(now.view["mode"], "a mode this console doesn't know")
        own, also, compared = await admin_preview(reads, "mode_change", {"mode": mode})
        shown = now.question(
            "Change the room's mode?",
            (f"From {old} to {MODE_NAMES[mode]}.", *own),
            also,
            (now.view["mode"], *compared),
        )
        return {"room": call.room, "mode": mode}, shown

    return also_of("/admin/mode", await ask(call, "/admin/mode", question))


ACTIONS: tuple[Action, ...] = (
    *map(_about_member, ABOUT_MEMBER),
    Action("{room}/end", frozenset(), _end, PEOPLE_PARTS),
    Action("{room}/mode", frozenset({"mode"}), _mode, ("list", "head", "members", "settings")),
)
