"""Shapes shared by every op rule: the entry view, the recovery hook and the rule pair."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from signal_rooms.log.rules.join_pass import PassCheck, check_join_pass
from signal_rooms.log.rules.state import RoomState


class EntryView(Protocol):
    """What a rule may read of an entry (U07's Entry satisfies this)."""

    @property
    def hash(self) -> str: ...

    @property
    def author(self) -> str: ...

    @property
    def body(self) -> Mapping[str, Any]: ...

    def saw(self, entry_hash: str) -> bool:
        """True iff the author could have seen placed entry `entry_hash` (U07's Entry.saw)."""
        ...

    def came_after(self, entry_hash: str) -> bool:
        """`saw` by place alone: its author's own numbering proves nothing here."""
        ...

    def is_newer_than(self, entry_hash: str) -> bool:
        """`came_after`, and dated later than `entry_hash` too."""
        ...

    def sits_on(self, entry_hash: str) -> bool:
        """True iff the entry was signed on top of `entry_hash` (its ancestor)."""
        ...

    def sits_on_vote(self, request: str) -> bool:
        """True iff the entry was signed on top of a vote on join request `request`."""
        ...

    def also_approved(self, request: str) -> bool:
        """True iff the entry's author approved join request `request`, anywhere in the log."""
        ...


# Returns a problem in words, or None when the entry's recovery signature is good.
RecoveryCheck = Callable[[RoomState, EntryView], str | None]


def refuse_recovery(state: RoomState, entry: EntryView) -> str | None:
    """Safe default until U09 wires the real check: no recovery-key op passes."""
    return "recovery key checks aren't wired yet"


def nothing_voided(graph: object, holders: object) -> dict[str, frozenset[str]]:
    """Safe default beside `refuse_recovery`: no use of the code counts, so none leaves out any."""
    return {}


@dataclass(frozen=True)
class Hooks:
    """Checks other units plug in (`join_pass` is real by default; tests may fake it)."""

    recovery: RecoveryCheck = refuse_recovery
    join_pass: PassCheck = check_join_pass
    voided: Callable[..., dict[str, frozenset[str]]] = nothing_voided
    contested: Callable[..., bool] = lambda graph, code: False


@dataclass(frozen=True)
class OpRule:
    """One op's rules. `check` returns a reason or None; `apply` runs only after it passed."""

    check: Callable[[RoomState, EntryView, Hooks], str | None]
    apply: Callable[[RoomState, EntryView], RoomState]
