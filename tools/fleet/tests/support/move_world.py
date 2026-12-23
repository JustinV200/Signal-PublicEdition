"""The link between two in-memory PCs, and the commands the owner can type on them."""

from support.fake_ops import NewOps, OldOps
from support.fake_pcs import Crash, Pc, World

from signal_fleet.errors import FleetError, LinkLost, PeerRefused
from signal_fleet.move import (
    OATH,
    Arriving,
    Oath,
    OldInfo,
    PeerChoice,
    cancel_departure,
    depart,
    finish_alone,
    take_back,
)

STAGING = ("receiving", "ready")


class Peer:
    """The old side's view of the new one, losing requests and replies at `link_rate`."""

    def __init__(self, sim: "Sim", old: Pc, new: Pc) -> None:
        self.sim, self.world, self.old, self.new = sim, sim.world, old, new

    def _call(self, request):
        if self.new.dead or self._lost():
            raise LinkLost("no answer")
        try:
            answer = request(self.sim.arriving(self.new))
            if self._lost():  # the answer was lost and the client sent it again
                answer = request(self.sim.arriving(self.new))
        except Crash as crash:
            if crash.pc is not self.new:
                raise
            self.sim.restart(crash.pc)
            raise LinkLost("the new PC went away") from None
        except FleetError as error:
            raise PeerRefused(str(error)) from None
        if self._lost():
            raise LinkLost("the answer was lost")
        return answer

    def _lost(self) -> bool:
        return self.sim.link_rate > 0 and self.sim.rng.random() < self.sim.link_rate

    def start(self, departure, info) -> str:
        tools_on = departure.was_on.tools_on()
        return self._call(
            lambda arriving: arriving.start(
                departure.migration, info, departure.has_identity, tools_on
            )
        )

    def send_listing(self, listing) -> list[str]:
        return self._call(lambda arriving: arriving.listing(listing))

    def send_files(self, listing, keys) -> list[str]:
        def request(arriving):
            arriving.require_staging()
            for entry in listing.entries:
                if entry.key in keys:
                    stored = {entry.key: (entry.size, entry.mtime_ns)}
                    self.world.op(self.new, lambda stored=stored: self.new.staged.update(stored))
            return []

        return self._call(request)

    def send_secrets(self) -> None:
        def request(arriving):
            arriving.require_staging()
            if self.old.identity:
                self.world.op(self.new, lambda: setattr(self.new, "arriving", True))

        self._call(request)

    def ready(self, digest) -> list[str]:
        def request(arriving):
            problems = arriving.ready(digest)
            if not problems:
                self.world.ready_digests[self.new.arrival.migration] = digest
            return problems

        return self._call(request)

    def release(self, migration) -> None:
        self._call(lambda arriving: arriving.release(migration))

    def cancel(self, migration) -> bool:
        return self._call(lambda arriving: arriving.cancel(migration))


class Sim:
    """A World plus the running commands: `old` is the PC being left in the current move."""

    def __init__(self, world: World, rng=None) -> None:
        self.world, self.rng = world, rng
        world.faults.rng = rng
        self.old, self.new = world.a, world.b
        self.link_rate = 0.0
        self.sworn_gone: Pc | None = None  # finished alone without it
        self._arriving: dict[str, Arriving] = {}

    def arriving(self, pc: Pc) -> Arriving:
        if pc.name not in self._arriving:
            self._arriving[pc.name] = Arriving(NewOps(self.world, pc))
        return self._arriving[pc.name]

    def restart(self, pc: Pc) -> None:
        """After a crash: memory is gone, the enabled daemons start again."""
        self._arriving.pop(pc.name, None)
        pc.reboot()

    def run(self, command) -> str | None:
        """Run one command; a crash or a refusal ends it. Returns the refusal's words."""
        try:
            command()
        except Crash as crash:
            self.restart(crash.pc)
        except FleetError as error:
            return str(error)
        return None

    def peer(self) -> Peer:
        return Peer(self, self.old, self.new)

    def old_migrate(self) -> None:
        departure = self.old.departure
        if self.old.dead or (departure and departure.phase == "finished"):
            return
        me = OldInfo(self.old.name, self.old.name, "win32", "head")
        choice = PeerChoice(self.new.name, self.new.name, me)
        peer = Peer(self, self.old, self.new)
        depart(OldOps(self.world, self.old), peer, choice)

    def new_migrate(self) -> None:
        arrival = self.new.arrival
        if not self.new.dead and arrival and arrival.phase in ("released", "placed"):
            self.arriving(self.new).finish()

    def old_cancel(self, reachable: bool = True) -> None:
        if not self.old.dead:
            peer = Peer(self, self.old, self.new) if reachable else None
            cancel_departure(OldOps(self.world, self.old), peer)

    def new_cancel(self) -> None:
        if not self.new.dead:
            self.arriving(self.new).cancel_here()

    def take_back(self) -> None:
        """Only ever a true override: the new PC is gone for good."""
        assert self.new.dead
        if not self.old.dead:
            self.world.overridden = True
            self.world.woken = None  # the other PC is truly gone, even if this is cut short
            take_back(OldOps(self.world, self.old), Oath(self.new.name, OATH))

    def take_back_moved_away(self) -> None:
        """`fleet take-back` on the new PC, which had moved to the one that is now gone."""
        assert self.old.dead
        self.world.overridden = True
        take_back(OldOps(self.world, self.new), Oath(self.old.name, OATH))

    def finish_alone(self) -> None:
        assert self.old.dead
        if not self.new.dead:
            self.world.overridden = True
            was_ready = self.new.arrival and self.new.arrival.phase == "ready"
            try:
                finish_alone(self.arriving(self.new), Oath(self.old.name, OATH))
            finally:
                if was_ready and self.new.arrival.alone:
                    self.sworn_gone = self.old  # until it turns up again

    def other_old_pc(self) -> None:
        """A third PC tries to move here while a move is staging."""
        arrival = self.new.arrival
        if self.new.dead or not arrival or arrival.phase not in STAGING:
            return
        info = OldInfo("gamma", "gamma", "linux", "head")
        refused = self.run(lambda: self.arriving(self.new).start("other", info, True, ()))
        assert refused or self.new.arrival.migration == arrival.migration

    def take_claim(self) -> None:
        """`jobhunt runner take` on the PC Signal is active on."""
        world = self.world
        for pc in (world.a, world.b):
            if pc.identity and not pc.away and not pc.dead:
                # It takes it from no other PC: that is the move's job, which check() asserts.
                pc.jobs = "claim"
                world.handed.discard(pc.name)
                world.check()

    def move_back(self) -> bool:
        """After a finished move, swap which PC is being left."""
        departure, arrival = self.old.departure, self.new.arrival
        done = arrival and arrival.phase == "done" and not self.old.dead and not self.new.dead
        if not done or not departure or departure.phase != "finished":
            return False
        if departure.migration != arrival.migration or self.world.woken:
            return False
        self.old, self.new = self.new, self.old
        self.world.overridden = False
        self.sworn_gone = None
        return True
