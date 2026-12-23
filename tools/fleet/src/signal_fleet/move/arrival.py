"""The new PC's side of the move order: one method per request of the old PC, then finish().

It takes over only after `release`, which the old PC sends once it has durably let go.
"""

import platform
from dataclasses import replace

from signal_fleet.errors import Refused
from signal_fleet.move.ops import Listing, NewOps, OldInfo
from signal_fleet.move.phases import Arrival

# Still undoable: files may arrive and a cancel drops them.
STAGING = ("receiving", "ready")
UNFINISHED = ("released", "placed")
OWN_IDENTITY = (
    "{pc} has its own rooms identity. If {pc} is the old PC, use --old there. If you don't want "
    "that identity, rename tools/rooms/.state on {pc} first"
)
# `fleet cancel` on a new PC that is "ready": no one-command drop, on purpose, since the old PC
# could then hand over to a copy that's gone.
ONLY_THE_OLD_PC = (
    "Only {old} can drop this now, because it may be about to hand over. On {old}, run "
    "`fleet cancel` with `fleet migrate --new` running here. If {old} says it has no move, run "
    "`fleet migrate --old` there and answer `no` at the end, then `fleet cancel`. If {old} is "
    "gone for good, run `fleet finish-alone` here."
)


class Arriving:
    """One arrival over `ops`. Holds the listing in memory; everything else is saved."""

    def __init__(self, ops: NewOps) -> None:
        self.ops = ops
        self._listing: Listing | None = None

    def start(
        self, migration: str, info: OldInfo, has_identity: bool, tools_on: tuple[str, ...]
    ) -> str:
        """Begin or rejoin a move from `info`'s PC; returns this PC's phase.

        Raises:
            Refused: another PC is moving here, an arrival is half finished, or this PC
                has a rooms identity and this isn't the move it holds.
            StillRunning: something here couldn't be turned off.
        """
        arrival = self.ops.load()
        if arrival and arrival.migration == migration:
            if arrival.phase in STAGING:
                self._turn_off(arrival)  # a reboot or crash may have come between
            return arrival.phase
        if self.ops.has_identity():
            raise Refused(OWN_IDENTITY.format(pc=platform.node()))
        if arrival and arrival.phase in UNFINISHED:
            raise Refused("an earlier move here isn't finished: run `fleet migrate --new` again")
        replacing = arrival is not None and arrival.phase in STAGING
        if replacing and arrival.peer_id != info.peer_id:
            raise Refused(f"{arrival.peer_name} is already moving to this PC")
        fresh = Arrival(
            v=1,
            migration=migration,
            peer_name=info.name,
            peer_id=info.peer_id,
            phase="receiving",
            has_identity=has_identity,
            # A replaced move turned these off, so only its saved list is true.
            was_on=arrival.was_on if replacing else self.ops.what_is_on(),
            digest=None,
            alone=False,
            held=(),
            sender_on=tools_on,
        )
        # Saved first: the record must never say "ready" over a dropped copy.
        self.ops.save(fresh)
        if replacing:
            self.ops.drop_staged()
        self._turn_off(fresh)
        return "receiving"

    def _turn_off(self, arrival: Arrival) -> None:
        self.ops.set_away("arriving", arrival.peer_name)
        self.ops.turn_off()

    def require_staging(self) -> Arrival:
        """The arrival that may still be sent files and secrets.

        Raises:
            Refused: there is none.
        """
        arrival = self.ops.load()
        if arrival is None or arrival.phase not in STAGING:
            raise Refused("this PC isn't receiving a move")
        return arrival

    @property
    def listing_now(self) -> Listing | None:
        """The listing last received by this run."""
        return self._listing

    def listing(self, listing: Listing) -> list[str]:
        """Take a new listing; returns the keys of the files this PC lacks."""
        arrival = self.require_staging()
        if arrival.phase == "ready":
            self.ops.save(replace(arrival, phase="receiving", digest=None, held=()))
        missing = self.ops.missing(listing)
        self._listing = listing
        return missing

    def ready(self, digest: str) -> list[str]:
        """Prepare everything that can fail; returns the problems, or saves "ready"."""
        arrival = self.ops.load()
        if arrival and arrival.phase != "receiving" and arrival.digest == digest:
            return []
        arrival = self.require_staging()
        if self._listing is None or self._listing.digest() != digest:
            raise Refused("the new PC doesn't have that list; run `fleet migrate` again")
        problems = self.ops.prepare(self._listing)
        if not problems:
            held = self.ops.held_tools()
            self.ops.save(replace(arrival, phase="ready", digest=digest, held=held))
        return problems

    def release(self, migration: str) -> None:
        """The old PC has let go. Repeatable.

        Raises:
            Refused: this isn't the move, or this PC never said it was ready.
        """
        arrival = self.ops.load()
        if arrival is None or arrival.migration != migration or arrival.phase == "receiving":
            raise Refused("this PC isn't ready for that move")
        if arrival.phase == "ready":
            self.ops.save(replace(arrival, phase="released"))

    def cancel(self, migration: str) -> bool:
        """Drop the move and turn back on what was on; False once it's too late."""
        arrival = self.ops.load()
        if arrival is None or arrival.migration != migration:
            return True
        if arrival.phase not in STAGING:
            return False
        self._drop(arrival)
        return True

    def cancel_here(self) -> None:
        """`fleet cancel` typed on the new PC.

        Raises:
            Refused: it's ready or later, so this command can't drop it.
        """
        arrival = self.ops.load()
        if arrival is None:
            return
        if arrival.phase == "ready":
            raise Refused(ONLY_THE_OLD_PC.format(old=arrival.peer_name))
        if arrival.phase in UNFINISHED:
            raise Refused("this PC is taking over: run `fleet migrate --new` to finish")
        if arrival.phase != "receiving":
            raise Refused("the move is finished")
        self._drop(arrival)

    def _drop(self, arrival: Arrival) -> None:
        # Out of "ready" before the staged copy goes, so nothing can place a half of it.
        self.ops.save(replace(arrival, phase="receiving", digest=None, held=()))
        self.ops.drop_staged()
        # A PC that had itself moved away stays moved away.
        moved_to = self.ops.moved_to()
        self.ops.set_away("moved" if moved_to else None, moved_to or "")
        self.ops.turn_on(arrival.was_on)
        self.ops.clear()

    def finish(self) -> None:
        """released -> placed -> done. Repeatable; does nothing when done.

        Raises:
            Refused: the old PC hasn't let go (or there is no move).
        """
        arrival = self.ops.load()
        if arrival is None or arrival.phase in STAGING:
            raise Refused("there is no handed over move to finish")
        if arrival.phase == "released":
            arrival = self._place(arrival)
        if arrival.phase == "placed":
            # Here, where a rerun comes back: an earlier departure must not outlive the arrival.
            self.ops.forget_departure()
            self._turn_on(arrival)
            self.ops.save(replace(arrival, phase="done"))

    def _place(self, arrival: Arrival) -> Arrival:
        self.ops.turn_off()  # takes the locks again after a restart
        self.ops.place()
        if arrival.has_identity:
            self.ops.activate_identity()
        # Before "placed" and never after, so a claim typed since survives a rerun.
        self.ops.clear_job_claim()
        self.ops.write_checklist()
        placed = replace(arrival, phase="placed")
        self.ops.save(placed)
        return placed

    def _turn_on(self, arrival: Arrival) -> None:
        self.ops.set_away(None, "")
        self.ops.turn_on(arrival.was_on, arrival.held, arrival.sender_on)
