"""What the move order does the same way on either PC: its record, away.json and the switches."""

import json

from signal_fleet.cli.context import Context
from signal_fleet.errors import Refused
from signal_fleet.link.wire import decode, encode
from signal_fleet.machine import Machine, has_identity
from signal_fleet.move import WasOn
from signal_fleet.paths import FleetPaths, save_json


def read_record(path, shape):
    """departure.json or arrival.json as its dataclass, or None.

    Raises:
        Refused: it's there and can't be read.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    try:
        return decode(shape, json.loads(text))
    except (ValueError, Refused):
        raise Refused(f"{path} can't be read, so fleet won't guess where the move stands") from None


class PcOps:
    """`signal_fleet.move.BothOps` over this PC. A subclass says which record it keeps."""

    shape: type
    other = "the other PC"  # its name, for words

    def __init__(self, ctx: Context, machine: Machine) -> None:
        self.ctx, self.machine = ctx, machine
        self.paths: FleetPaths = ctx.paths
        self.stayed_off: list[str] = []  # what the last turn_on left off

    @property
    def record(self):
        """Where this side's record is."""
        raise NotImplementedError

    def load(self):
        return read_record(self.record, self.shape)

    def save(self, state) -> None:
        save_json(self.record, encode(state))

    def clear(self) -> None:
        self.record.unlink(missing_ok=True)

    def set_away(self, state: str | None, other: str) -> None:
        if state is None:
            self.paths.away.unlink(missing_ok=True)
            return
        save_json(self.paths.away, {"v": 1, "state": state, "other": other})

    def what_is_on(self) -> WasOn:
        self.machine.forget_stopped()  # asked once, at the start of a new move
        return self.machine.what_is_on()

    def turn_off(self) -> None:
        self.ctx.say("Turning Signal off on this PC and checking that nothing is left running...")
        self.machine.turn_off()
        self.ctx.say("Signal is off on this PC.")

    def turn_on(
        self, was_on: WasOn, held: tuple[str, ...] = (), also: tuple[str, ...] = ()
    ) -> None:
        self.ctx.say("Turning Signal on again on this PC...")
        self.stayed_off = self.machine.turn_on(was_on, held, also, old_name=self.other)

    def has_identity(self) -> bool:
        return has_identity(self.paths)
