"""In-memory PCs for the move-order test: what each saves, and the rules checked after every op.

A crash keeps what a PC has "on disk" (everything on the PC object) and loses the rest.
"""

from dataclasses import dataclass, field

from signal_fleet.move import Arrival, Departure, Roots

# Task or unit name -> tool id. The two PCs differ as a Windows and a Linux install do: at first
# trading is on at alpha and only registered at beta, mail-digest isn't registered at beta, and
# jobhunt has a timer.
ALPHA_TASKS = {
    "Console": "console",
    "Rooms": "rooms",
    "Trading": "trading",
    "Digest": "mail-digest",
    "signal-jobhunt.timer": "jobhunt",
}
BETA_TASKS = {
    "signal-console": "console",
    "signal-rooms": "rooms",
    "signal-trading.timer": "trading",
    "signal-jobhunt.timer": "jobhunt",
}
ROOTS = Roots("win32", "C:/made-up/Signal", "C:/made-up", {})


class Crash(BaseException):
    """The PC lost power. BaseException, so no handler in the code under test swallows it."""

    def __init__(self, pc: "Pc") -> None:
        super().__init__(pc.name)
        self.pc = pc


@dataclass
class Pc:
    """One PC's disk and daemons."""

    name: str
    registered: dict  # task or unit name -> tool id
    enabled: set  # the names that are on
    platform: str = "win32"
    identity: bool = False  # identity.json is there, so it opens
    moved: bool = False  # identity.moved.json
    arriving: bool = False  # identity.arriving.json
    jobs: str | None = None  # jobhunt's runner.json: None (none), "claim" or "let go"
    running: set = field(default_factory=set)
    proven: bool = False  # off was proven and the move or cancel hasn't ended
    away: tuple | None = None
    departure: Departure | None = None
    arrival: Arrival | None = None
    staged: dict = field(default_factory=dict)  # key -> (size, mtime_ns)
    prepared: str | None = None
    version: int = 0  # of its files
    diverged: bool = False  # a commit the old PC doesn't have
    dead: bool = False
    truth: set = field(default_factory=set)  # what the owner has on

    def __post_init__(self) -> None:
        self.running, self.truth = set(self.enabled), set(self.enabled)

    def tools_of(self, names: set) -> set:
        return {self.registered[name] for name in names}

    def named(self, tools) -> set:
        return {name for name, tool in self.registered.items() if tool in tools}

    @property
    def may_apply(self) -> bool:
        """jobhunt's rule: Windows may unless it let go; Linux only with a claim."""
        return self.jobs != "let go" if self.platform == "win32" else self.jobs == "claim"

    def reboot(self) -> None:
        self.running = set(self.enabled)


class World:
    """The PCs, the faults and the rules."""

    def __init__(self, has_identity: bool = True, held: tuple[str, ...] = ()) -> None:
        self.a = Pc("alpha", ALPHA_TASKS, set(ALPHA_TASKS), identity=has_identity, jobs="claim")
        self.b = Pc("beta", BETA_TASKS, {"signal-console"}, platform="linux")
        # What rule (f) expects, taken from the PCs when a move begins, per migration.
        self.old_had_on: dict[str, set] = {}
        self.new_had_on: dict[str, set] = {}
        self.handed: set[str] = set()  # PCs that handed over and must stay "let go"
        self.has_identity = has_identity
        self.held = held
        self.faults = Faults()
        self.woken: Pc | None = None  # the owner swore it was gone, and was wrong
        self.overridden = False
        # migration -> the digest last answered "ready"; None when a test doesn't record them.
        self.ready_digests: dict[str, str] | None = {}
        self.confirm_handover = True
        self.confirm_changing = True
        self.switch_fails = False

    def op(self, pc: Pc, effect=lambda: None):
        """One step on `pc`: it can crash just before or just after."""
        self.faults.maybe_crash(pc)
        result = effect()
        self.check()
        self.faults.maybe_crash(pc)
        return result

    def check(self) -> None:
        """Rules (a), (d) and (g) and the jobs ones; the rest where they can be broken."""
        for pc, other in ((self.a, self.b), (self.b, self.a)):
            ready = pc.arrival and pc.arrival.phase == "ready"
            if ready and not pc.dead and not other.dead:
                departure = other.departure
                assert departure and departure.migration == pc.arrival.migration, "(g) forgotten"
                assert departure.phase in ("asked", "moved", "finished"), "(g) not asked"
            departure = pc.departure
            if departure and departure.phase in ("moved", "finished") and pc.identity:
                arriving = pc.away and pc.away[0] == "arriving"
                assert arriving, f"{pc.name} says it moved away, with its identity"
            if pc.name in self.handed:
                assert pc.jobs == "let go", f"{pc.name} handed over and may apply again"
        claims = [
            pc
            for pc in (self.a, self.b)
            if pc.jobs == "claim" and not pc.dead and pc is not self.woken
        ]
        assert len(claims) <= 1, "two PCs claim to apply for jobs"
        for pc in (self.a, self.b):
            if pc.proven:
                assert not pc.running and not pc.enabled, f"(d) {pc.name} has daemons on"
        holders = [pc for pc in (self.a, self.b) if pc.identity and not pc.dead]
        if self.woken in holders and len(holders) > 1:
            # A false override: the woken PC must still start nothing until it hands over.
            assert self.woken.away and not self.woken.running, "(a) the woken PC is running"
            return
        assert len(holders) <= 1, "(a) two identities that open"


class Faults:
    """When a PC crashes: at random by `rate`, or at one counted op."""

    def __init__(self) -> None:
        self.rng = None
        self.rate = 0.0
        self.crash_at: tuple[str, int] | None = None  # PC name, its n-th op
        self.counts: dict[str, int] = {}

    def maybe_crash(self, pc: Pc) -> None:
        self.counts[pc.name] = count = self.counts.get(pc.name, 0) + 1
        if self.crash_at == (pc.name, count) or (self.rate and self.rng.random() < self.rate):
            raise Crash(pc)
