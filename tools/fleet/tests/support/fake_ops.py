"""The move's ops over an in-memory PC: every call is one step that can crash."""

from support.fake_pcs import ROOTS, Pc, World

from signal_fleet.errors import StillRunning
from signal_fleet.move import Entry, Listing, WasOn


class Ops:
    """What both sides do; `OldOps` and `NewOps` add theirs."""

    side = ""

    def __init__(self, world: World, pc: Pc) -> None:
        self.world, self.pc = world, pc

    def _op(self, effect=lambda: None):
        return self.world.op(self.pc, effect)

    def load(self):
        return self._op(lambda: getattr(self.pc, self.side))

    def save(self, state) -> None:
        def effect():
            stored = getattr(self.pc, self.side)
            if stored is None or stored.phase in ("finished", "done"):
                if stored is None or stored.migration != state.migration:
                    assert set(state.was_on.enabled) == self.pc.truth, "(e) was_on read too late"
            else:
                assert state.was_on == stored.was_on, "(e) was_on changed"
            self._check_phase(stored, state)
            setattr(self.pc, self.side, state)
            if state.phase in ("done", "finished"):
                self.pc.truth = set(self.pc.enabled)
                self.pc.proven = False

        self._op(effect)

    def _check_phase(self, stored, state) -> None:
        """What must hold as `state` is saved over `stored`."""

    def clear(self) -> None:
        def effect():
            stored = getattr(self.pc, self.side)
            assert self.pc.enabled == set(stored.was_on.enabled), "not restored as it was"
            self.pc.truth = set(self.pc.enabled)
            setattr(self.pc, self.side, None)

        self._op(effect)

    def set_away(self, state: str | None, other: str) -> None:
        self._op(lambda: setattr(self.pc, "away", (state, other) if state else None))

    def what_is_on(self) -> WasOn:
        enabled = tuple(sorted(self.pc.enabled))
        tools = {name: self.pc.registered[name] for name in enabled}
        return self._op(lambda: WasOn(enabled, enabled, False, tools))

    def has_identity(self) -> bool:
        return self._op(lambda: self.pc.identity)

    def turn_off(self) -> None:
        for name in sorted(self.pc.enabled):
            self._op(lambda name=name: self._switch(name, False))
        # Only before a proof: a later hand start of a daemon is an accepted limit.
        if self.world.switch_fails and not self.pc.proven:
            self.world.switch_fails = False
            raise StillRunning("close rooms, then run this again")
        self._op(lambda: self.pc.running.clear())
        self._op(lambda: setattr(self.pc, "proven", True))

    def turn_on(
        self, was_on: WasOn, held: tuple[str, ...] = (), also: tuple[str, ...] = ()
    ) -> None:
        self._op(lambda: setattr(self.pc, "proven", False))
        names = set(was_on.enabled) | self.pc.named(also)
        for name in sorted(names - self.pc.named(held)):
            self._op(lambda name=name: self._switch(name, True))

    def _switch(self, name: str, on: bool) -> None:
        for switches in (self.pc.enabled, self.pc.running):
            switches.add(name) if on else switches.discard(name)


class OldOps(Ops):
    side = "departure"

    def collect(self) -> Listing:
        entries = tuple(
            Entry("signal", name, 10, self.pc.version if name == "live.log" else 0, False)
            for name in ("a.txt", "live.log")
        )
        return self._op(lambda: Listing(entries, (), ROOTS, ()))

    def _check_phase(self, stored, state) -> None:
        if stored is None or stored.migration != state.migration:
            self.world.old_had_on[state.migration] = self.pc.tools_of(self.pc.enabled)
        if state.phase == "moved" and (stored is None or stored.phase != "moved"):
            self.world.handed.add(self.pc.name)
            if self.world.woken is self.pc:
                self.world.woken = None  # it has handed over: the false override is past

    def identity_is_moved(self) -> bool:
        return self._op(lambda: self.pc.moved)

    def hand_over(self) -> None:
        def effect():
            assert self.pc.proven, "handover without the rooms lock"
            new = self.world.b if self.pc is self.world.a else self.world.a
            migration = self.pc.departure.migration
            digests = self.world.ready_digests
            arrival = new.arrival
            assert arrival and arrival.migration == migration, "(c) the new PC has no record"
            assert arrival.phase != "receiving" and arrival.digest, "(c) not ready"
            # Past "ready" the old PC was only told the phase; in it, it asked for one listing.
            if arrival.phase == "ready" and digests is not None:
                assert arrival.digest == digests.get(migration), "(c) another listing"
            assert self.pc.jobs == "let go", "handed over without letting the jobs go"
            self.world.handed.add(self.pc.name)
            self.pc.identity, self.pc.moved = False, True

        self._op(effect)

    def let_go_of_jobs(self) -> None:
        self._op(lambda: setattr(self.pc, "jobs", "let go"))

    def jobs_let_go(self) -> bool:
        return self._op(lambda: self.pc.jobs == "let go")

    def take_back(self) -> None:
        def effect():
            if self.pc.moved:
                self.pc.identity, self.pc.moved = True, False

        self._op(effect)

    def confirm_changing(self, names: list[str]) -> bool:
        assert names
        return self._op(lambda: self.world.confirm_changing)

    def confirm_handover(self) -> bool:
        return self._op(lambda: self.world.confirm_handover)

    def after_handover(self) -> None:
        self._op()


class NewOps(Ops):
    side = "arrival"

    def _check_phase(self, stored, state) -> None:
        if stored is None or stored.migration != state.migration:
            self.world.new_had_on[state.migration] = set(self.pc.truth)
        if state.phase == "placed" and stored.phase != "placed":
            assert self.pc.jobs is None, "placed with a runner.json"
        if state.phase == "done":
            # (f): what was on here before, and what the old PC had on and is set up here.
            expected = self.world.new_had_on[state.migration] | self.pc.named(
                self.world.old_had_on[state.migration]
            )
            expected -= self.pc.named(self.world.held)
            assert self.pc.enabled == expected, f"(f) {self.pc.enabled} is not {expected}"

    def clear_job_claim(self) -> None:
        def effect():
            self.pc.jobs = None
            self.world.handed.discard(self.pc.name)

        self._op(effect)

    def moved_to(self) -> str | None:
        departure = self.pc.departure
        finished = departure and departure.phase == "finished"
        return self._op(lambda: departure.peer_name if finished else None)

    def missing(self, listing: Listing) -> list[str]:
        return self._op(
            lambda: [
                e.key for e in listing.entries if self.pc.staged.get(e.key) != (e.size, e.mtime_ns)
            ]
        )

    def prepare(self, listing: Listing) -> list[str]:
        if self.pc.diverged:
            return self._op(lambda: ["push this PC's commits and pull them on the old one"])
        self._op(lambda: setattr(self.pc, "prepared", listing.digest()))
        return []

    def held_tools(self) -> tuple[str, ...]:
        return self._op(lambda: self.world.held)

    def place(self) -> None:
        def effect():
            assert self.pc.prepared == self.pc.arrival.digest, "placing what wasn't prepared"

        self._op(effect)

    def activate_identity(self) -> None:
        def effect():
            old = self.world.b if self.pc is self.world.a else self.world.a
            assert not old.identity or self.world.overridden, "(b) the old PC hasn't let go"
            assert self.pc.arriving or self.pc.identity, "nothing to activate"
            self.pc.identity, self.pc.arriving, self.pc.moved = True, False, False

        self._op(effect)

    def write_checklist(self) -> None:
        self._op()

    def forget_departure(self) -> None:
        self._op(lambda: setattr(self.pc, "departure", None))

    def drop_staged(self) -> None:
        def effect():
            self.pc.arriving, self.pc.prepared = False, None
            self.pc.staged = {}

        self._op(effect)
