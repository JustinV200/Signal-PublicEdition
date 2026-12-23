"""`deletes-send`: the owner's yes to deleting held files from every member's folder.

Part of rooms/actions/asking. The daemon's digest of the held list goes with the write, so it
is read inside the question and reaches no reply, row or log.
"""

from typing import Any

from signal_console.rooms import RoomsError, is_hex
from signal_console.rooms.actions.asking.now import RoomNow
from signal_console.rooms.actions.asking.run import ask
from signal_console.rooms.actions.model import Action, Call, unreadable
from signal_console.rooms.checks import int_field
from signal_console.rooms.errors import daemon_error
from signal_console.rooms.power import SAMPLE_CUT, said

PATH = "/files/deletes/send"
MAX_COUNT = 10_000_000
SHOWN_PATHS = 5
CHANGED_WORDS = "The list of held files changed. Nothing was deleted. Look again and retry."


async def _send(call: Call) -> dict[str, Any]:
    count = int_field(call.body, "count", 1, MAX_COUNT)

    async def question() -> Any:
        reads = call.reads()
        held = await reads.get("/files/deletes")
        if held["held"] != count:
            raise RoomsError(409, "changed_meanwhile", CHANGED_WORDS)
        digest, sample = held.get("digest"), held["sample"]
        if not is_hex(digest, 64):
            raise daemon_error()
        now = await RoomNow.read(reads)
        theirs = [said("File", path, SAMPLE_CUT) for path in sample[:SHOWN_PATHS]]
        if rest := count - len(theirs):
            theirs.append(f"and {rest} more")
        shown = now.question(
            "Delete these files for everyone?",
            (f"{count} files will be deleted from every member's folder.",),
            tuple(theirs),
            (digest, sample),
        )
        return {"room": call.room, "count": count, "digest": digest}, shown

    deleted = (await ask(call, PATH, question)).get("sent")
    if type(deleted) is not int:
        raise unreadable(PATH)
    return {"sent": deleted, "held": await _still_held(call)}


async def _still_held(call: Call) -> int | None:
    """What a fresh read says is left, or None when it can't be read."""
    try:
        return (await call.reads().get("/files/deletes"))["held"]
    except RoomsError:  # the send is done; "not known" is the honest answer
        return None


ACTION = Action("{room}/deletes-send", frozenset({"count"}), _send, ("files",))
