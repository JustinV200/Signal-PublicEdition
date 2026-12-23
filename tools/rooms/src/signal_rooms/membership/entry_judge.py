"""Judges a trial replay: did the change take effect, and what else would it change?

Part of membership; entry_parent.py tries parents and asks this module about each. A room state
is flattened into facts, `(kind, *key) -> value`, so "today's state plus this change" and the
state after the trial compare one fact at a time. A difference in what was asked is `missed`,
any other difference is a `Change` the caller must be told about.
"""

from collections.abc import Callable, Hashable, Iterable, Mapping
from typing import Any, NamedTuple

from signal_rooms.content import LogView
from signal_rooms.log.rules import RoomState, effective_mode
from signal_rooms.log.rules.state import STATUS_PENDING
from signal_rooms.signing import canonical_bytes

Fact = tuple[str, ...]  # the kind, then what it is about (a key, an entry hash, a setting)
Values = dict[Fact, Hashable]


class Change(NamedTuple):
    """One fact that differs from today's state plus the change; None means the fact is absent."""

    fact: Fact
    wanted: Any
    got: Any


class Judgement(NamedTuple):
    """`missed`: asked for but not so after the trial. `changes`: everything else that differs."""

    missed: tuple[Change, ...]
    changes: tuple[Change, ...]


def _requests(state: RoomState) -> Values:
    """Who must approve each open join request."""
    return {
        ("request", h): r.voters for h, r in state.requests.items() if r.status == STATUS_PENDING
    }


def _approvals(state: RoomState) -> Values:
    """Apart from the requests, so losing one vote isn't mistaken for losing another."""
    pending = ((h, r) for h, r in state.requests.items() if r.status == STATUS_PENDING)
    return {("approval", h, voter): True for h, r in pending for voter in r.approvals}


def _recovery(state: RoomState) -> Values:
    key = (state.recovery_key or {}).get("public_key")
    return {("recovery",): (key, state.recovery_pending, state.owner_epoch)}


def _order(state: RoomState) -> Values:
    """Who takes over next, and which manager wins a tie."""
    by_age = tuple(sorted(state.members, key=state.members.__getitem__))
    return {("order",): (tuple(sorted(state.managers, key=state.managers.__getitem__)), by_age)}


# kind -> how to read its facts. Everything a RoomState holds is here except `counter`, a revoked
# code, a settled join request and a former member's admission, which change nothing for anyone.
READERS: dict[str, Callable[[RoomState], Values]] = {
    "owner": lambda s: {("owner",): s.owner},
    "ended": lambda s: {("ended",): s.ended},
    "member": lambda s: {("member", k): True for k in s.members},
    "kicked": lambda s: {("kicked", k): True for k in s.kicked},
    "recovery": _recovery,
    "mode": lambda s: {("mode",): s.mode},
    "setting": lambda s: {("setting", k): canonical_bytes(v) for k, v in s.settings.items()},
    "manager": lambda s: {("manager", k): True for k in s.managers},
    "powers": lambda s: {("powers", k): v for k, v in s.powers.items()},
    "grant": lambda s: {("grant", k, g): True for k, held in s.grants.items() for g in held},
    "member_mode": lambda s: {("member_mode", k): effective_mode(s, k) for k in s.members},
    "epoch": lambda s: {("epoch", k): s.admitted.get(k) for k in s.members},
    "cutoff": lambda s: {("cutoff", k): (c.last_aseq, c.last_item) for k, c in s.cutoffs.items()},
    "code": lambda s: {("code", h): True for h, c in s.codes.items() if not c.revoked},
    "invite": lambda s: {("invite", h): True for h in s.invites},
    "request": _requests,
    "approval": _approvals,
    "endpoint": lambda s: {("endpoint", k): node for k, node in s.endpoints.items()},
    "order": _order,
}
# How much a difference matters, worst first: people and ownership, then what they may do, then
# small things. Three kinds aren't state but name an entry: `clear` (a placed clear), `entry` (it
# stops counting) and `vote` (entry_parent.py's: a vote someone's admission rests on).
TIERS = (
    frozenset({"owner", "ended", "member", "kicked", "recovery", "vote"}),
    frozenset(
        {"mode", "setting", "manager", "powers", "grant", "member_mode", "epoch", "cutoff"}
        | {"code", "invite", "clear"}
    ),
    frozenset({"request", "approval", "endpoint", "order"}),
    frozenset({"entry"}),
)


def tier(fact: Fact) -> int:
    """The index in TIERS of the fact's kind (0 is the worst to lose)."""
    return next(i for i, kinds in enumerate(TIERS) if fact[0] in kinds)


def severity(changes: Iterable[Change]) -> tuple[int, ...]:
    """How many changes there are per tier; a lower tuple is the better trial."""
    found = [tier(change.fact) for change in changes]
    return tuple(found.count(i) for i in range(len(TIERS)))


def _facts(state: RoomState) -> Values:
    return {fact: value for read in READERS.values() for fact, value in read(state).items()}


def _is_asked(fact: Fact, before: Values, wanted: Values, got: Values) -> bool:
    """Whether missing this fact means the change didn't happen. These don't:
    - the order (every admission moves it);
    - who must approve a request that is open (a parent from before someone joined leaves them out);
    - the mode of a member who is lost (losing the member is the news);
    - the device, mode and membership of someone the change lets in, if they are in: an old entry of
      their own can count again with them.
    """
    kind = fact[0]
    if kind == "request":
        return fact not in got
    if kind in ("member_mode", "endpoint", "epoch"):
        member = ("member", fact[1])
        if member in wanted and member not in before:
            return False  # whether they are in is a fact of its own
        return kind != "member_mode" or member not in wanted or member in got
    return kind != "order"


def compare(today: RoomState, expected: RoomState, actual: RoomState) -> Judgement:
    """How `actual` differs from `expected`, which is `today` with only the change applied."""
    before, wanted, got = _facts(today), _facts(expected), _facts(actual)
    missed, changes = [], []
    for fact in sorted(wanted.keys() | got.keys()):
        if wanted.get(fact) == got.get(fact):
            continue
        asked = before.get(fact) != wanted.get(fact) and _is_asked(fact, before, wanted, got)
        (missed if asked else changes).append(Change(fact, wanted.get(fact), got.get(fact)))
    return Judgement(tuple(missed), tuple(changes))


class Setters:
    """Finds the placed entry that gave a fact its value today: what a draft must have seen for
    that value to stay. Remembers its answers, so many trials cost one walk per kind."""

    def __init__(self, view: LogView) -> None:
        self._view = view
        self._found: dict[Fact, str | None] = {}

    def of(self, facts: Iterable[Fact]) -> dict[Fact, str | None]:
        """fact -> the last entry that changed it, or None if nothing placed ever did."""
        facts = list(facts)
        # These facts name their entry themselves.
        named = {f: f[1] if self._view.is_placed(f[1]) else None for f in facts if _is_entry(f)}
        missing = {f for f in facts if f not in named and f not in self._found}
        self._found |= self._walk(missing)
        return named | {f: self._found[f] for f in facts if f not in named}

    def _walk(self, missing: set[Fact]) -> dict[Fact, str | None]:
        found: dict[Fact, str | None] = {}
        order = self._view.order
        newer = self._read(self._view.current(), missing)
        for at in range(len(order) - 1, -1, -1):
            left = missing - found.keys()
            if not left:
                break
            older = self._read(self._view.state_at(order[at - 1]) if at else None, left)
            found |= {f: order[at] for f in left if newer.get(f) != older.get(f)}
            newer = older
        return found | {f: None for f in missing - found.keys()}

    @staticmethod
    def _read(state: RoomState | None, facts: set[Fact]) -> Mapping[Fact, Hashable]:
        """The facts of the kinds in `facts` (none before the create entry)."""
        if state is None:
            return {}
        return {f: v for kind in {f[0] for f in facts} for f, v in READERS[kind](state).items()}


def _is_entry(fact: Fact) -> bool:
    return fact[0] in ("clear", "entry", "vote")
