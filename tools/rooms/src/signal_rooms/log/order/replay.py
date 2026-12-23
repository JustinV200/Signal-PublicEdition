"""Replay a room's stored entries into one deterministic order and state.

The same set of entries gives the same result on every replica, whatever order they arrived in.
A use of an owner's recovery code leaves out entries of the old owner (Rules.voided); that changes
what can be placed, so the walk restarts with those entries banned until the bans stop growing.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Generic

from signal_rooms.log.order.graph import LogGraph
from signal_rooms.log.order.rule_api import Rules, StateT
from signal_rooms.log.order.walk import walk
from signal_rooms.log.record_api import VerifiedRecord


@dataclass(frozen=True)
class ReplayResult(Generic[StateT]):  # noqa: UP046 (plan fixes this shape)
    """The outcome of replaying a room."""

    room_id: str | None  # the create entry's hash
    order: tuple[str, ...]
    head: str | None  # last placed entry
    state: StateT | None
    states: Mapping[str, StateT]  # state after each placed entry (U10 reads this)
    dropped: Mapping[str, str]  # hash -> reason
    waiting: tuple[str, ...]  # missing parent, or under a missing parent
    equivocations: tuple[tuple[str, str, tuple[str, ...]], ...]


def replay(records: Iterable[VerifiedRecord], rules: Rules[StateT]) -> ReplayResult[StateT]:
    """Order and apply every record. Pure: the same set in any order gives the same result.

    Raises RuntimeError if the ban loop doesn't settle (a bug: bans only grow, and start over only
    when another use turns out not to count).
    """
    graph = LogGraph(records)
    equivocations = graph.equivocations()
    if graph.root is None:
        waiting = tuple(sorted(graph.entries))
        return ReplayResult(None, (), None, None, {}, {}, waiting, equivocations)
    banned: frozenset[str] = frozenset()
    # Shortcut: bans only grow, except when a use turns out not to be placed: then they start over
    # without it. Deterministic, and each use is lifted at most once.
    lifted: set[str] = set()  # uses that turned out not to count: they leave nothing out
    for _ in range(2 * len(graph.entries) + 1):
        result = walk(graph, rules, banned)
        cuts = rules.voided(graph, result.states.values())
        added = frozenset().union(*(c for use, c in cuts.items() if use not in lifted)) - banned
        if not added and (failed := cuts.keys() - lifted - result.states.keys()):
            lifted |= failed
            banned = frozenset()
            continue
        if not added:
            waiting = tuple(sorted(set(graph.entries) - result.visited))
            head = result.order[-1] if result.order else None
            return ReplayResult(
                graph.root,
                result.order,
                head,
                rules.settle(graph, result.state),
                result.states,
                result.dropped,
                waiting,
                equivocations,
            )
        banned |= added
    raise RuntimeError("replay did not settle: the set of voided entries kept growing")
