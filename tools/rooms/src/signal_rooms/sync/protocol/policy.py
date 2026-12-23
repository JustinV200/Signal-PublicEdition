"""The receiver's policy: who may send which frame, decided before the body is decoded.

Part of sync/protocol. A frame type is allowed only if a unit registered it; the registration
names which peer kinds may send it, whether it is content (needs us to be a member of a live
room) and the lowest mode both sides need. `refusal` is pure, so the whole table is testable.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from signal_rooms.log.rules import mode_allows
from signal_rooms.sync.peers import PeerKind
from signal_rooms.wire import Request

if TYPE_CHECKING:
    from signal_rooms.sync.rooms import OpenRoom

# frames that carry only the log: a pending, paired or kicked peer may swap them
SYNC_KINDS_LOG = frozenset({PeerKind.MEMBER, PeerKind.PENDING, PeerKind.PAIRED, PeerKind.KICKED})
MEMBERS_ONLY = frozenset({PeerKind.MEMBER})


@dataclass(frozen=True)
class Sender:
    """Who sent a frame: its node (from the link), its key and kind in the frame's room."""

    node: str
    key: str | None
    kind: PeerKind
    room: "OpenRoom | None"
    room_id: str | None = None  # the room the frame named (room is None if we don't know it)


# A handler returns the reply body; raise ValueError for an error reply in words.
Handler = Callable[[Request, Sender], dict[str, Any]]


@dataclass(frozen=True)
class Registration:
    """One frame type's handler and what it needs from the sender and from us."""

    handler: Handler
    kinds: frozenset[PeerKind] = MEMBERS_ONLY
    content: bool = True
    min_mode: str | None = None


def refusal(registration: Registration | None, sender: Sender) -> str | None:
    """Why the frame is refused (in words), or None to let it through. Checked in this order."""
    if registration is None:
        return "not supported here"
    room = sender.room
    if room is None and sender.room_id is not None:
        return "unknown room"
    if sender.kind not in registration.kinds:
        return "not a member of this room"
    if room is None:
        return None  # a room-less frame (presence): the kind check was all there is
    if registration.content and not room.content_open():
        return "no content in this room now"
    needed = registration.min_mode
    modes = (room.mode_of(sender.key), room.own_mode()) if needed else ()
    if needed and not all(mode_allows(mode, needed) for mode in modes):
        return "not allowed in this mode"
    return None
