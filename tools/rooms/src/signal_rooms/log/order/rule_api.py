"""The rules interface the orderer calls (implemented by `log/rules`, faked in tests).

Order never decides what an op means: it asks these methods. Keeping the interface here means
`log/order` depends only on `signal_rooms.log`, and the rules package only has to match this
Protocol structurally.
"""

from collections.abc import Hashable, Iterable, Mapping
from typing import TYPE_CHECKING, Protocol, TypeVar

if TYPE_CHECKING:
    from signal_rooms.log.order.graph import Entry, LogGraph

StateT = TypeVar("StateT")

# Priority of an entry that passes its check: lower sorts first. Opaque to the orderer.
Rank = tuple[int, int, int]


Holder = tuple[str | None, str | None]  # the owner, and the public key of the owner's code


class Rules(Protocol[StateT]):
    """Pure room rules over an immutable state."""

    def empty(self, room_id: str) -> StateT:
        """The state before the create entry."""
        ...

    def check(self, state: StateT, entry: "Entry") -> str | None:
        """None if the entry is allowed at this place, else the reason it isn't."""
        ...

    def apply(self, state: StateT, entry: "Entry") -> StateT:
        """The new state after the entry. Only called after `check` passed."""
        ...

    def rank(self, state: StateT, entry: "Entry") -> Rank:
        """Priority of an entry that passes its check."""
        ...

    def subject(self, entry: "Entry") -> str | None:
        """Conflict key: same-subject entries conflict when the later one's author couldn't have
        seen the earlier (Entry.saw). None never conflicts."""
        ...

    def voided(self, graph: "LogGraph", states: "Iterable[StateT]") -> Mapping[str, frozenset[str]]:
        """Entry -> the entries that don't count if it does, given the states walked through."""
        ...

    def settle(self, graph: "LogGraph", state: StateT) -> StateT:
        """The final state, once every entry is placed or dropped."""
        ...

    def holder(self, state: StateT) -> Holder:
        """Who holds the room in `state`: the owner, and the public key of the owner's code."""
        ...

    def removes(self, entry: "Entry", holder: Holder) -> str | None:
        """Whose authority `entry` ends while `holder` has the room (muted.py), or None."""
        ...

    def uses_code(self, entry: "Entry", holder: Holder) -> bool:
        """True if `entry` hands the room over with `holder`'s code (muted.py)."""
        ...

    def is_authority(self, state: StateT, author: str) -> bool:
        """True if `author` is the owner or a manager in `state`."""
        ...

    def is_recovery(self, state: StateT, author: str) -> bool:
        """True if `author` is the room's current recovery key in `state`."""
        ...

    def roles_key(self, state: StateT) -> Hashable:
        """Hashable summary of everything `check` reads (roles, members, kicked, pending
        requests, codes, recovery key). Entries that fail `check` are re-checked only when
        this changes."""
        ...
