"""`{room}/leave`, for anyone but the owner: deleting your copy asks, keeping it doesn't.

Part of rooms/actions/asking. An owner's leave is held with the rest of ownership: no dialog,
no write. A recovery code the page sends is never read or passed on.
"""

from typing import Any

from signal_console.rooms import RoomsError
from signal_console.rooms.actions.also import also_of
from signal_console.rooms.actions.asking.now import RoomNow
from signal_console.rooms.actions.asking.preview import admin_preview
from signal_console.rooms.actions.asking.run import ask
from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.checks import flag_field
from signal_console.rooms.errors import not_built

PATH = "/admin/leave"
# How both of the daemon's messages start when the leave is signed but files stayed. TODO:
# match its code once it sends one.
LEFT_FILES_WORDS = "You left the room, but "


async def _leave(call: Call) -> dict[str, Any]:
    delete = flag_field(call.body, "deleteCopy")
    if (await RoomNow.read(call.reads())).is_owner:
        raise not_built()
    body = {"room": call.room, "delete_copy": delete}
    if not delete:
        reply = await call.write(PATH, body)
        call.record("changed", "Left a room and kept the copy.")
        return {"deleted": False, **also_of(PATH, reply)}

    async def question() -> Any:
        reads = call.reads()
        now = await RoomNow.read(reads)
        if now.is_owner:
            raise RoomsError(409, "changed_meanwhile", "You own this room now. Nothing changed.")
        _, also, compared = await admin_preview(reads, "leave", {})
        shown = now.question(
            "Leave this room and delete your copy?",
            ("Your copy of the files is deleted, with any changes that haven't synced yet.",),
            also,
            compared,
        )
        return body, shown

    try:
        reply = await ask(call, PATH, question)
    except RoomsError as error:
        if not (error.daemon_words or "").startswith(LEFT_FILES_WORDS):
            raise
        call.record("changed", "Left a room; some of its files weren't deleted.")
        return {"deleted": False, "words": error.words, "also": None}
    return {"deleted": True, **also_of(PATH, reply)}


ACTION = Action(
    "{room}/leave",
    frozenset({"deleteCopy", "recoveryCode"}),
    _leave,
    ("list", "head", "members", "settings"),
)
