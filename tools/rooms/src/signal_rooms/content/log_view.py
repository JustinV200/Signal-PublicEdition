"""A read-only view of a replayed room log: the states content items are judged against.

Part of content/. Built from a replay result, so it is a pure function of the stored log entries
and never of arrival order. Rebuild it whenever the log changes.
"""

from collections.abc import Callable, Mapping
from functools import cached_property

from signal_rooms.log import LogStore
from signal_rooms.log.order import ReplayResult, Rules, replay
from signal_rooms.log.rules import RoomState
from signal_rooms.log.rules.state import STATUS_PENDING, Cutoff


class LogView:
    """The room as replayed: its current state, the state at any placed head, and cut-offs."""

    def __init__(self, result: ReplayResult[RoomState], parents: Mapping[str, str | None]) -> None:
        """`parents` maps every stored log entry to its parent (None for create)."""
        self._result = result
        self._parents = parents
        self._joined: dict = {}
        self._cutoffs: dict[tuple[str, str], Cutoff | None] = {}

    @classmethod
    def from_store(cls, store: LogStore, rules: Rules[RoomState]) -> "LogView":
        """Replay everything the store holds with `rules`."""
        records = [r for h in store.hashes() if (r := store.get(h)) is not None]
        parents = {r.hash: r.body["parent"] for r in records}
        return cls(replay(records, rules), parents)

    @property
    def room_id(self) -> str | None:
        """The create entry's hash, or None while the log has no usable create."""
        return self._result.room_id

    @property
    def head(self) -> str | None:
        """The last placed entry, which new items carry."""
        return self._result.head

    def current(self) -> RoomState:
        """The state at the head. Raises ValueError while the room has no create entry."""
        if self._result.state is None:
            raise ValueError("the room has no create entry yet")
        return self._result.state

    def has_member(self, key: str) -> bool:
        """Whether `key` is a member at the current head (False while the log has no create)."""
        state = self._result.state
        return state is not None and key in state.members

    def state_at(self, head: str) -> RoomState | None:
        """The state after entry `head`.

        A dropped entry (an invalid or voided one) counts as its nearest placed ancestor. An
        unknown or still waiting entry gives None: the log hasn't caught up with the item.
        """
        while head not in self._result.states:
            if head not in self._result.dropped:
                return None
            parent = self._parents.get(head)
            if parent is None:
                return None
            head = parent
        return self._result.states[head]

    def state_for(self, head: str, author: str) -> RoomState | None:
        """The state to judge `author`'s item at `head` by: `state_at(head)`, or the state right
        after their admission when their join was still pending there and that request got in.

        A later entry can re-order concurrent votes, so the vote a new member saw complete their
        join (and posted on) may no longer be the one that did.
        """
        state = self.state_at(head)
        if state is None or author in state.members:
            return state
        waiting = {
            h
            for h, r in state.requests.items()
            if r.joiner == author and r.status == STATUS_PENDING
        }
        for request in sorted(waiting):
            if (author, request) not in self._joined:
                self._joined[author, request] = self._find_joined(author, request)
            if (joined := self._joined[author, request]) is not None:
                return joined
        return state

    def _find_joined(self, author: str, request: str) -> RoomState | None:
        """The first state in which `request` had made `author` a member, if any."""
        for entry_hash in self._result.order:
            state = self._result.states[entry_hash]
            if author in state.members and state.admitted.get(author) == request:
                return state
        return None

    def is_placed(self, entry_hash: str) -> bool:
        """Whether the replay placed `entry_hash` (False if dropped, waiting or unknown)."""
        return entry_hash in self._result.states

    def latest(self, matches: Callable[[str], bool]) -> str | None:
        """The last placed entry whose hash `matches` accepts, or None."""
        return next((h for h in reversed(self._result.order) if matches(h)), None)

    @property
    def order(self) -> tuple[str, ...]:
        """The placed entries' hashes, oldest first."""
        return self._result.order

    @cached_property
    def _positions(self) -> dict[str, int]:
        """Each placed entry's index in `order`, built once per view."""
        return {entry_hash: at for at, entry_hash in enumerate(self._result.order)}

    def position(self, entry_hash: str) -> int | None:
        """Where the placed entry `entry_hash` falls in `order`, or None if it isn't placed."""
        return self._positions.get(entry_hash)

    def seen_position(self, head: str) -> int | None:
        """The position whoever signed at `head` had seen up to. A dropped `head` counts as its
        nearest placed ancestor; an unknown or waiting one saw nothing (None)."""
        while head not in self._positions:
            parent = self._parents.get(head) if head in self._result.dropped else None
            if parent is None:
                return None
            head = parent
        return self._positions[head]

    def placed_by(self, head: str, entry_hash: str) -> bool:
        """Whether the placed entry `entry_hash` is ordered no later than `head`, i.e. whoever
        signed at `head` counts as having seen it (the reading of log/order/places.py)."""
        seen, at = self.seen_position(head), self.position(entry_hash)
        return seen is not None and at is not None and at <= seen

    def epoch(self, head: str, author: str) -> str | None:
        """The admission `author` held at `head` (the entry that admitted them), if known."""
        state = self.state_for(head, author)
        return None if state is None else state.admitted.get(author)

    def epoch_cutoff(self, author: str, admission: str) -> Cutoff | None:
        """The cut-off that ended `author`'s admission (a kick, leave or rotate), if it ended."""
        key = (author, admission)
        if key not in self._cutoffs:
            self._cutoffs[key] = self._find_cutoff(author, admission)
        return self._cutoffs[key]

    def _find_cutoff(self, author: str, admission: str) -> Cutoff | None:
        """Walk the order: once `admission` holds, the first change of the author's cut-off."""
        admitted, before = False, None
        for entry_hash in self._result.order:
            state = self._result.states[entry_hash]
            cutoff = state.cutoffs.get(author)
            if admitted and cutoff != before:
                return cutoff
            admitted = admitted or state.admitted.get(author) == admission
            before = cutoff
        return None
