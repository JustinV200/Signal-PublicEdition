"""A room's files on this PC: open one, show one, or ask members for the held ones again.

Part of rooms/actions/plain. None posts anything to the room, so none needs a dialog. Open and
Show start a program here: like every write route they aren't on the phone door, and the daemon
checks the file again at the press.
"""

from collections.abc import Callable, Mapping
from typing import Any

from signal_console.rooms.actions.model import Action, unreadable
from signal_console.rooms.actions.one_call import Field, plain
from signal_console.rooms.actions.takes import text_of
from signal_console.rooms.shapes.fields import PATH_CHARS

RESTORE = "/files/deletes/restore"


def _asked(raw: Mapping[str, Any]) -> dict[str, Any]:
    """How many files were asked for; they arrive later, so this never says they are back."""
    if type(raw.get("restored")) is not int:
        raise unreadable(RESTORE)
    return {"restored": raw["restored"]}


def _launched(path: str, key: str) -> Callable[[Mapping[str, Any]], dict[str, Any]]:
    """Nothing to add to our reply, but without the daemon's `key` we can't say it happened."""

    def reply(raw: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(raw.get(key), str):
            raise unreadable(path)
        return {}

    return reply


def _launch(tail: str, path: str, key: str) -> Action:
    """One press, one call, with the room path the row carries, untouched."""
    field = Field("path", "path", text_of(PATH_CHARS))
    return plain(tail, path, field, reply=_launched(path, key))


ACTIONS = (
    _launch("{room}/file-open", "/files/open", "opened"),
    _launch("{room}/file-show", "/files/show", "shown"),
    plain("{room}/deletes-restore", RESTORE, reply=_asked, changed=("files",)),
)
