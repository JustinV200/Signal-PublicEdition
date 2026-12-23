"""Where each visited entry fell in one walk, and so what an entry's author could have seen.

An entry's parent is the head its author had: the last entry placed in the author's own replay.
That replay held more than the parent's ancestors, so ancestry under-counts what was seen.
Instead every visited entry gets a mark: a placed entry's mark is its order index + 1; a dropped
entry takes its parent's mark (its author's children had it placed locally).
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from signal_rooms.log.order.graph import Entry


class Places:
    """Marks for one walk; answers "could e's author have seen x"."""

    def __init__(self) -> None:
        self._marks: dict[str, int] = {}
        self._placed: set[str] = set()

    def place(self, entry_hash: str) -> None:
        """Record that `entry_hash` was just placed (it gets the next mark)."""
        self._marks[entry_hash] = len(self._placed) + 1
        self._placed.add(entry_hash)

    def drop(self, entry_hash: str, parent: str | None) -> None:
        """Record a dropped entry: it takes its parent's mark (0 with no parent)."""
        self._marks[entry_hash] = self._marks.get(parent, 0) if parent else 0

    def saw(self, entry: "Entry", other: str) -> bool:
        """True iff the entry came after `other` by place, or `other` is its author's own earlier
        entry. seq is signed, so a lying seq only changes how the liar's own entries are read.
        """
        if self.came_after(entry, other):
            return True
        if entry.parent not in self._marks or other not in self._placed:
            return False
        earlier = entry.graph.entry(other)
        return earlier.author == entry.author and earlier.body["seq"] < entry.body["seq"]

    def came_after(self, entry: "Entry", other: str) -> bool:
        """True iff `other` is placed and was ordered no later than `entry`'s parent.

        Deliberate choice: an entry is read against everything ordered up to its parent. A late
        entry the walk orders ahead of an unanchored head counts as seen by entries built on that
        head, since every replica holding it would have shown it there. The tree can't tell more.
        Every ancestor placed before the parent satisfies this. One still unplaced doesn't (its
        children are in play while it is refused): ask `Entry.sits_on` for that proof.
        """
        parent = entry.parent
        if parent is None or other not in self._placed or parent not in self._marks:
            return False
        return self._marks[other] <= self._marks[parent]
