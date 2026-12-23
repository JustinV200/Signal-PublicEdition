"""An action that is one daemon write: check the fields, send, shape the reply.

Part of rooms/actions.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from signal_console.rooms import RoomsError, room_index
from signal_console.rooms.actions.also import also_of
from signal_console.rooms.actions.model import Action, Call
from signal_console.rooms.power import NAME_CUT, said


@dataclass(frozen=True)
class Field:
    """One body field.

    Attributes:
        name: The console's name.
        key: The daemon's name.
        take: `take(body, name)` gives the value or raises `bad_request`.
        optional: Left out of the daemon's body when the page left it out.
    """

    name: str
    key: str
    take: Callable[[Mapping[str, Any], str], Any]
    optional: bool = False


async def room_words(call: Call) -> str:
    """` Room: "…"` for an activity row, or "" when the name can't be read."""
    if call.room is None:
        return ""
    try:
        entry = (await room_index(call.service.client)).find(call.room)
    except RoomsError:  # the write is done; a row without the name is better than a failure
        return ""
    return "" if entry is None else " " + said("Room", entry.name, NAME_CUT)


def one_call(
    path: str,
    *fields: Field,
    reply: Callable[[Mapping[str, Any]], dict[str, Any]] = lambda raw: {},
    fixed: Mapping[str, Any] = MappingProxyType({}),
    row: tuple[str, str] | None = None,
) -> Callable[[Call], Any]:
    """An `Action.run` that writes `{"room", **fixed, **fields}` to `path` once.

    Args:
        path: The daemon path.
        fields: The body's fields; absent optional ones are left out.
        reply: What the daemon's reply adds to ours.
        fixed: Values the daemon always gets.
        row: `(kind, words)` of the activity row; the room's name follows the words.
    """

    async def run(call: Call) -> dict[str, Any]:
        room = {} if call.room is None else {"room": call.room}
        values = {
            field.key: field.take(call.body, field.name)
            for field in fields
            if not (field.optional and field.name not in call.body)
        }
        raw = await call.write(path, {**room, **fixed, **values})
        if row:
            call.record(row[0], row[1] + await room_words(call))
        return {**reply(raw), **also_of(path, raw)}

    return run


def plain(
    tail: str, path: str, *fields: Field, changed: tuple[str, ...] = (), **options: Any
) -> Action:
    """The `Action` of a `one_call`: its body keys are the fields' names."""
    names = frozenset(field.name for field in fields)
    return Action(tail, names, one_call(path, *fields, **options), changed)
