"""Entries that can't anchor: signed beside the entry that ended their author's authority.

An anchored entry is placed ahead of a rival that nobody else built on (walk.py). Without this,
two managers the owner removed could build on each other's old-dated entries, and so put a change
of theirs ahead of a kick everyone has seen. Someone removed by a kick, a demote or their own
leave anchors with what they signed before it (it sits on that) and after it (that sits on it),
but not with what sits beside it: nobody could tell that from an entry dated back.

The exception: a removal the owner signed (their own leave too) mutes nobody if it sits beside a
use of the owner's code (a hand-over or a rotate). Whoever held the room, or the owner key, before
that use can still sign one there, to unprotect the use itself.
"""

from collections.abc import Callable, Sequence

from signal_rooms.log.order.graph import LogGraph, Span


class _Group:
    """Some entries' spans, to ask whether any of them is beside another entry. Two entries are
    beside each other when one's span ends before the other's starts, so two numbers will do."""

    def __init__(self) -> None:
        self._first_end: int | None = None
        self._last_start = -1

    def add(self, span: Span) -> None:
        self._first_end = span.end if self._first_end is None else min(self._first_end, span.end)
        self._last_start = max(self._last_start, span.start)

    def has_one_beside(self, span: Span) -> bool:
        """True iff one of them neither is, nor sits on, nor sits under the entry at `span`."""
        if self._first_end is None:
            return False
        return self._first_end <= span.start or self._last_start >= span.end


def muted_entries(
    graph: LogGraph,
    layers: Sequence[str],
    owner: str | None,
    removes: Callable[[str], str | None],
    uses_code: Callable[[str], bool],
) -> frozenset[str]:
    """The entries beside a removal of their author.

    `layers`: the entries to judge. `removes`: whose authority an entry ends. `uses_code`: whether
    it uses the code of `owner`, who owns the room now.
    """
    uses = _Group()
    for entry_hash in layers:
        if uses_code(entry_hash):
            uses.add(graph.span(entry_hash))
    removals: dict[str, _Group] = {}  # by the person removed
    for entry_hash in layers:
        if (person := removes(entry_hash)) is None:
            continue
        span = graph.span(entry_hash)
        if graph.entry(entry_hash).author != owner or not uses.has_one_beside(span):
            removals.setdefault(person, _Group()).add(span)
    return frozenset(
        h
        for h in layers
        if (group := removals.get(graph.entry(h).author)) and group.has_one_beside(graph.span(h))
    )
