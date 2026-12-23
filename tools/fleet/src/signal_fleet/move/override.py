"""The owner's two overrides, for when the other PC is gone for good."""

from dataclasses import dataclass, replace

from signal_fleet.errors import Refused
from signal_fleet.move.arrival import UNFINISHED, Arriving
from signal_fleet.move.departure import has_let_go, jobs_words
from signal_fleet.move.ops import OldOps

OATH = "it will never run Signal again"


@dataclass(frozen=True)
class Oath:
    """What the owner typed: the other PC's name, then the sentence."""

    name: str
    sentence: str

    def require(self, peer_name: str) -> None:
        """
        Raises:
            Refused: either line is wrong.
        """
        if self.name.strip().casefold() != peer_name.casefold() or self.sentence.strip() != OATH:
            raise Refused(f"type the name {peer_name}, then exactly: {OATH}")


def take_back(ops: OldOps, oath: Oath) -> str | None:
    """`fleet take-back` on the old PC: this PC is Signal again. Repeatable until it's through.

    Returns:
        Words the command shows the owner, or None.

    Raises:
        Refused: the move hasn't reached the handover question, or the oath is wrong.
    """
    departure = ops.load()
    if departure is None or not (departure.phase == "asked" or has_let_go(ops, departure)):
        raise Refused("there is no handed over move to take back; see `fleet cancel`")
    oath.require(departure.peer_name)
    if departure.phase != "asked":
        # First, so that a crash never leaves "moved" beside an identity with its own name.
        departure = replace(departure, phase="asked")
        ops.save(departure)
    ops.take_back()
    ops.set_away(None, "")
    ops.turn_on(departure.was_on)
    words = jobs_words(ops)
    # Last, so a take-back cut short still knows what was on.
    ops.clear()
    return words


def finish_alone(arriving: Arriving, oath: Oath) -> None:
    """`fleet finish-alone` on the new PC: take over without the old PC's release.

    Raises:
        Refused: this PC isn't ready, or the oath is wrong.
    """
    arrival = arriving.ops.load()
    # "released" and "placed" by this override: an earlier finish-alone was cut short.
    resumed = arrival is not None and arrival.alone and arrival.phase in UNFINISHED
    if arrival is None or not (arrival.phase == "ready" or resumed):
        raise Refused("this only works once this PC has everything and is ready")
    oath.require(arrival.peer_name)
    if arrival.phase == "ready":
        arriving.ops.save(replace(arrival, phase="released", alone=True))
    arriving.finish()
