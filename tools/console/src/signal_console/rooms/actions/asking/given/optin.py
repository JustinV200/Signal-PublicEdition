"""`{room}/opt-in`: take the room's higher mode on this PC, to the summary the page showed.

Part of rooms/actions/asking/given. The dialog is built from a fresh summary; if that isn't the
one the page showed, nothing is asked or sent.
"""

from collections.abc import Mapping
from typing import Any

from signal_console.rooms import RoomsError, bad_request, is_hex
from signal_console.rooms.actions.asking.now import RoomNow
from signal_console.rooms.actions.asking.run import ask
from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.checks import flag_field
from signal_console.rooms.reads import RoomReads
from signal_console.rooms.shapes import room_summary

PATH = "/admin/opt_in"
MODE_NAMES = {
    "full_trust": "Full trust",
    "secure": "Secure",
    "read_only_agent": "Read-only agent",
    "chat_only": "Chat only",
}
# What each thing a mode allows gives the room, by the summary's `allows` key.
GIVES = (
    ("sharedFolder", "Files in the room folder sync between this PC and members."),
    ("roomSkills", "Room skills you approve can run on this PC."),
    ("roomAgent", "The room agent can use the tools you allow for this room."),
    ("requestsToYourMain", "Members' agents can send requests to your main agent."),
    ("codeWipSharing", "Work in progress in repos you link goes to members."),
    ("intents", "Members see what your agents say they plan to work on."),
)
READ_ONLY_AGENT = "The room agent can answer. Nothing touches your computer."
SHARING = {
    "on": "Agents on this PC can put files in this room without asking you.",
    "ask": "Agents on this PC can ask you to put files in this room.",
    "off": "Agents on this PC can't put files in this room.",
    None: "Couldn't check whether agents here may put files in this room.",
}
STALE_WORDS = "The room changed since you checked. Check again."
TRUST_WORDS = 'Tick "I know these people" first.'


def _gives(summary: Mapping[str, Any]) -> list[str]:
    lines = [words for key, words in GIVES if summary["allows"][key]]
    if summary["mode"] == "read_only_agent":
        return [READ_ONLY_AGENT]
    return lines


async def _sharing_line(reads: RoomReads) -> str:
    """What the daemon says agents may do; never the assumed default."""
    answer = await reads.maybe("/code/share/setting")
    value = answer.value if answer.is_known else None
    return SHARING[value["file_sharing"] if value else None]


async def _opt_in(call: Call) -> dict[str, Any]:
    seen = call.body.get("summary")
    if not is_hex(seen, 64):
        raise bad_request("summary must be the summary's hash")
    is_trusted = flag_field(call.body, "trustConfirm")

    async def question() -> Any:
        reads = call.reads()
        summary = room_summary(await reads.get("/admin/opt_in/summary"))
        if summary["hash"] != seen:
            raise RoomsError(409, "changed_meanwhile", STALE_WORDS)
        mode = summary["mode"]
        if mode == "full_trust" and not is_trusted:
            raise bad_request(TRUST_WORDS)
        lines = [f"This gives the room ({len(summary['members'])} members):", *_gives(summary)]
        if mode == "full_trust":
            lines.append(await _sharing_line(reads))
        lines.append("Only the owner can lower it again, or you leave.")
        now = await RoomNow.read(reads)
        shown = now.question(
            f"Opt in to {MODE_NAMES[mode]} in this room?", tuple(lines), compared=(seen,)
        )
        return {"room": call.room, "summary": seen, "trust_confirm": is_trusted}, shown

    await ask(call, PATH, question)
    return {}


ACTION = Action(
    "{room}/opt-in",
    frozenset({"summary", "trustConfirm"}),
    _opt_in,
    ("list", "head", "members", "settings", "agent", "skills", "files", "code"),
)
