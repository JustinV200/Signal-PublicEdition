"""`{room}/share-setting`: whether agents on this PC may put files in the room.

Part of rooms/actions/asking/given. Only `on` asks: with `ask` every file still waits for the
owner's own yes, and `off` takes away.
"""

from typing import Any

from signal_console.rooms.actions.asking.now import RoomNow
from signal_console.rooms.actions.asking.run import ask, take_away
from signal_console.rooms.actions.model import Action, Call, unreadable
from signal_console.rooms.checks import choice_field

PATH = "/code/share/setting"
# The quiet choices -> the activity row.
QUIET_ROWS = {
    "off": "Turned agents' file sharing off.",
    "ask": "Agents now ask before they share a file.",
}


async def _turn_on(call: Call) -> dict[str, Any]:
    async def question() -> Any:
        reads = call.reads()
        current = (await reads.get(PATH))["file_sharing"]
        now = await RoomNow.read(reads)
        shown = now.question(
            "Let agents share files without asking?",
            (
                "Agents on this PC can put files in this room's folder without asking you.",
                "Every member gets them.",
            ),
            compared=(current,),
        )
        return {"room": call.room, "file_sharing": "on"}, shown

    return await ask(call, PATH, question)


async def _share_setting(call: Call) -> dict[str, Any]:
    sharing = choice_field(call.body, "sharing", ("on", "ask", "off"))
    if sharing == "on":
        reply = await _turn_on(call)
    else:
        body = {"room": call.room, "file_sharing": sharing}
        reply = await take_away(call, PATH, body, QUIET_ROWS[sharing])
    if reply.get("file_sharing") not in ("on", "ask", "off"):
        raise unreadable(PATH)
    return {"sharing": reply["file_sharing"]}


ACTION = Action("{room}/share-setting", frozenset({"sharing"}), _share_setting, ("settings",))
