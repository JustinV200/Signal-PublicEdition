"""What each side of a move saves: departure.json on the old PC, arrival.json on the new one."""

from dataclasses import dataclass

from signal_fleet.move.was_on import WasOn

# The phases, in order.
OLD = ("off", "sending", "asked", "moved", "finished")
NEW = ("off", "receiving", "ready", "released", "placed", "done")


@dataclass(frozen=True)
class Departure:
    """The old PC's record of a move. `was_on` is saved once, before the first switch."""

    v: int
    migration: str
    peer_name: str
    peer_id: str
    phase: str  # one of OLD
    has_identity: bool  # whether there is a rooms identity to hand over
    was_on: WasOn
    at: str  # ISO time the move started


@dataclass(frozen=True)
class Arrival:
    """The new PC's record of a move."""

    v: int
    migration: str
    peer_name: str
    peer_id: str
    phase: str  # one of NEW
    has_identity: bool
    was_on: WasOn
    digest: str | None  # the listing it is ready for
    alone: bool  # finished by the owner's override, without the old PC
    held: tuple[str, ...]  # tools with a config left behind, which stay off
    sender_on: tuple[str, ...]  # tool ids the old PC had on, turned on here too
