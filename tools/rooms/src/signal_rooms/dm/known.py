"""Our direct messages as their logs have them.

Part of dm/. The index says which rooms are direct messages and with whom; everything else (who is
in, whether it ended, the folder's yeses) comes from the replayed log.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from signal_rooms.log.rules import RoomState, effective_mode
from signal_rooms.membership.admin import AdminDeps
from signal_rooms.membership.join import JoinDeps, JoinError
from signal_rooms.store import RoomEntry, get_room, load_rooms

WAITING = "waiting"  # the other person hasn't joined
OPEN = "open"
ENDED = "ended"


@dataclass(frozen=True)
class Dm:
    """One direct message: its index row, its state now and what the log says."""

    entry: RoomEntry
    log: RoomState

    @property
    def status(self) -> str:
        """WAITING, OPEN or ENDED."""
        if self.log.ended:
            return ENDED
        assert self.log.dm is not None  # a direct message's create entry always names both
        return OPEN if self.log.dm.partner in self.log.members else WAITING

    @property
    def ours(self) -> bool:
        """Whether we started it (their card is what we'd accept; ours is what we send)."""
        return self.log.dm is not None and self.entry.dm == self.log.dm.partner

    @property
    def joined(self) -> bool:
        """Whether both people were ever in."""
        return self.log.dm is not None and self.log.dm.partner in self.log.admitted


def load_dms(deps: JoinDeps, person: str | None = None) -> list[Dm]:
    """Every direct message that is open here, those with `person` only if given."""
    entries = [e for e in load_rooms(deps.state_dir, dms=True) if e.dm is not None]
    return list(_opened(deps, (e for e in entries if person in (None, e.dm))))


def _opened(deps: JoinDeps, entries: Iterable[RoomEntry]) -> Iterable[Dm]:
    for entry in entries:
        room = deps.engine.rooms.get(entry.room_id)
        if room is None:
            continue  # its log folder can't be read just now
        with room.lock:
            state = room.view.current() if room.view.room_id else None
        if state is not None and state.dm is not None:
            yield Dm(entry, state)


def current(dms: Iterable[Dm]) -> Dm | None:
    """The one of `dms` (all with one person) to show: the open one with the lowest id, else the
    newest waiting one, else the newest ended one that both had joined."""
    ordered = sorted(dms, key=lambda d: d.entry.room_id)
    opened = [d for d in ordered if d.status == OPEN]
    if opened:
        return opened[0]
    newest = sorted(ordered, key=lambda d: d.entry.added_at, reverse=True)
    waiting = [d for d in newest if d.status == WAITING]
    ended = [d for d in newest if d.status == ENDED and d.joined]
    return next(iter(waiting + ended), None)


def dm_entry(deps: JoinDeps, room_id: str) -> RoomEntry:
    """The index row of a direct message.

    Raises:
        JoinError: there is none with this id.
    """
    entry = get_room(deps.state_dir, room_id)
    if entry is None or entry.dm is None:
        raise JoinError("No such direct message.")
    return entry


def admin_of(deps: JoinDeps) -> AdminDeps:
    """The admin actions' view of `deps` (ending a direct message is a leave)."""
    return AdminDeps(deps.identity, deps.state_dir, deps.rooms_home, deps.engine, deps.clock)


def folder_flags(state: RoomState, own_key: str, partner: str) -> dict[str, bool]:
    """`{folder, you, them}`: whether the folder is on, and who said yes."""
    yes = state.dm.yes if state.dm else frozenset()
    return {
        "folder": effective_mode(state, own_key) == "chat_folder",
        "you": own_key in yes,
        "them": partner in yes,
    }
