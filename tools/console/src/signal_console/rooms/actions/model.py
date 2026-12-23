"""What an action is: `Call` (one request), `Action` (one route) and how its writes go out.

Part of rooms/actions. Every plain write goes through `sent`, the one place a lost reply is
told as "couldn't tell whether it happened".
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from signal_console.rooms import RoomsError, RoomsService
from signal_console.rooms.errors import daemon_error
from signal_console.rooms.power import NoAnswer
from signal_console.rooms.reads import RoomReads

# After these the write may or may not have happened (a dead or silent daemon took nothing).
_UNSURE = frozenset({"daemon_timeout", "daemon_error"})


async def sent[T](path: str, writing: Awaitable[T]) -> T:
    """Await one write to `path`; it is never retried.

    Raises:
        NoAnswer: The reply was lost, so the write may have happened.
        RoomsError: Anything else; nothing changed.
    """
    try:
        return await writing
    except RoomsError as error:
        if error.code in _UNSURE:
            raise NoAnswer(path, error) from None
        raise


def unreadable(path: str) -> NoAnswer:
    """For a write to `path` that was answered with a reply that makes no sense."""
    return NoAnswer(path, daemon_error())


@dataclass(frozen=True)
class Call:
    """One request to an action.

    Attributes:
        service: The rooms service.
        room: The {room} of the path (64 hex), or None for a route without one.
        body: The page's JSON body; only the action's fields are in it.
        record: Adds an activity row (kind, text).
    """

    service: RoomsService
    room: str | None
    body: Mapping[str, Any] = field(repr=False)
    record: Callable[[str, str], None] = field(repr=False)

    def reads(self) -> RoomReads:
        """Fresh reads of this room; each call is a new one, so no answer is reused."""
        return RoomReads(self.service.client, self.room)

    async def write(self, path: str, body: Mapping[str, Any]) -> dict[str, Any]:
        """The guarded client's `write`, through `sent`."""
        return await sent(path, self.service.client.write(path, body))


@dataclass(frozen=True)
class Action:
    """One write route.

    Attributes:
        tail: The path after /api/rooms/, such as "create" or "{room}/kick".
        fields: The body's allowed keys.
        run: Does it and returns what the reply adds to `ok`.
        changed: The room.changed parts to publish afterwards (none: publish nothing).
    """

    tail: str
    fields: frozenset[str]
    run: Callable[[Call], Awaitable[dict[str, Any]]]
    changed: tuple[str, ...] = ()
