"""The log as a tree: every entry has one parent, so the stored records form a tree under `create`.

`LogStore` already verified signatures, shape and room, so this only reads `hash`, `author`,
`body["parent"]` and `body["op"]`. "Concurrent" means neither entry is an ancestor of the other.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, NamedTuple

from signal_rooms.log.record_api import VerifiedRecord

if TYPE_CHECKING:
    from signal_rooms.log.order.places import Places

CREATE_OP = "create"


class Span(NamedTuple):
    """An entry's number in a depth-first walk, and the first number after its descendants'."""

    start: int
    end: int


@dataclass(frozen=True)
class Entry:
    """One stored log entry, plus a handle on the graph it sits in."""

    hash: str
    author: str
    body: Mapping[str, Any]
    graph: "LogGraph" = field(repr=False, compare=False)
    places: "Places | None" = field(default=None, repr=False, compare=False)

    @property
    def op(self) -> str:
        """The entry's op name."""
        return self.body["op"]

    @property
    def parent(self) -> str | None:
        """Hash of the parent entry; None only for create."""
        return self.body.get("parent")

    @property
    def beside(self) -> tuple[str, ...]:
        """The entries on other branches a use of the recovery code names (log/recovery)."""
        return tuple(self.body.get("beside", ()))

    def saw(self, entry_hash: str) -> bool:
        """True iff this entry's author could have seen placed entry `entry_hash` (see places.py).

        Raises RuntimeError on an entry that isn't from a walk.
        """
        if self.places is None:
            raise RuntimeError("saw() needs an entry from a walk")
        return self.places.saw(self, entry_hash)

    def came_after(self, entry_hash: str) -> bool:
        """`saw` by place alone, not by its author's own numbering: a person's second device can
        number an entry after one it never saw, such as the request that let them back in.

        Raises RuntimeError on an entry that isn't from a walk.
        """
        if self.places is None:
            raise RuntimeError("came_after() needs an entry from a walk")
        return self.places.came_after(self, entry_hash)

    def is_newer_than(self, entry_hash: str) -> bool:
        """`came_after`, and dated later too: one ordered ahead of it may still be from later."""
        earlier = self.graph.entry(entry_hash)
        return self.came_after(entry_hash) and earlier.body["ts"] < self.body["ts"]

    def sits_on(self, entry_hash: str) -> bool:
        """True iff `entry_hash` is an ancestor of this entry: proof that it came after it."""
        return self.graph.is_above(self.hash, entry_hash)

    def sits_on_vote(self, request: str) -> bool:
        """True iff this entry was signed on top of an entry naming `request`, such as a vote."""
        return any(self.sits_on(vote) for vote in self.graph.naming(request))

    def also_approved(self, request: str) -> bool:
        """True iff this entry's author approved `request` too, anywhere in the log."""
        return self.graph.has_approved(self.author, request)


class LogGraph:
    """All stored entries of one room, indexed by hash and by parent."""

    def __init__(self, records: Iterable[VerifiedRecord]) -> None:
        self.entries: dict[str, Entry] = {}
        for record in records:
            self.entries[record.hash] = Entry(record.hash, record.author, record.body, self)
        self._children: dict[str, list[str]] = defaultdict(list)
        self._spans: dict[str, Span] | None = None
        self._naming: dict[str, list[str]] = defaultdict(list)  # join request -> votes on it
        for entry in self.entries.values():
            if entry.parent is not None:
                self._children[entry.parent].append(entry.hash)
            if "request" in entry.body:
                self._naming[entry.body["request"]].append(entry.hash)
        self._namers: dict[str, list[str]] = defaultdict(list)
        for entry in self.entries.values():
            for named in entry.beside:
                self._namers[named].append(entry.hash)
        for siblings in self._children.values():
            siblings.sort()
        # The store can't hold two creates of one room, so 0 or 2+ roots means "no usable
        # root": replay then leaves everything waiting.
        roots = [e.hash for e in self.entries.values() if e.op == CREATE_OP and e.parent is None]
        self.root: str | None = roots[0] if len(roots) == 1 else None

    def entry(self, entry_hash: str) -> Entry:
        """The entry with this hash. Raises KeyError if unknown."""
        return self.entries[entry_hash]

    def children(self, entry_hash: str) -> list[str]:
        """Hashes of the entries whose parent is `entry_hash`, sorted."""
        return list(self._children.get(entry_hash, ()))

    def naming(self, request: str) -> list[str]:
        """Hashes of the entries that name the join request `request` (in no set order)."""
        return list(self._naming.get(request, ()))

    def namers(self, entry_hash: str) -> list[str]:
        """The entries that name `entry_hash` in `beside`."""
        return self._namers.get(entry_hash, [])

    def has_approved(self, author: str, request: str) -> bool:
        """Whether `author` signed an approve of `request`, counted or not."""
        votes = map(self.entry, self._naming.get(request, ()))
        return any(vote.op == "approve" and vote.author == author for vote in votes)

    def above(self, entry_hash: str) -> frozenset[str]:
        """Every descendant of `entry_hash`. Not kept: a set per entry is a lot of memory, so the
        rules ask `is_above` instead."""
        found: set[str] = set()
        todo = [entry_hash]
        while todo:
            kids = self._children.get(todo.pop(), ())
            found.update(kids)
            todo += kids
        return frozenset(found)

    def after(self, entry_hash: str) -> set[str]:
        """Every entry that can't have been signed before `entry_hash`: what sits on it, and what
        names one of those, and so on."""
        found: set[str] = set()
        todo = [entry_hash]
        while todo:
            current = todo.pop()
            new = {*self._children.get(current, ()), *self._namers.get(current, ())} - found
            found |= new
            todo += new
        return found

    def span(self, entry_hash: str) -> Span:
        """The entry's place in a depth-first walk. The whole tree is numbered at the first call."""
        if self._spans is None:
            self._spans = self._number()
        return self._spans[entry_hash]

    def is_above(self, entry_hash: str, other: str) -> bool:
        """True iff `other` is an ancestor of `entry_hash` (False if either is unknown)."""
        if entry_hash not in self.entries or other not in self.entries:
            return False
        under = self.span(other)
        return under.start < self.span(entry_hash).start < under.end

    def _number(self) -> dict[str, Span]:
        """Every entry's span. Entries whose parent isn't stored start trees of their own."""
        spans: dict[str, Span] = {}
        starts: dict[str, int] = {}
        todo = [(h, False) for h, e in self.entries.items() if e.parent not in self.entries]
        while todo:
            entry_hash, is_done = todo.pop()
            if is_done:  # everything above it is numbered
                spans[entry_hash] = Span(starts[entry_hash], len(starts))
                continue
            starts[entry_hash] = len(starts)
            todo.append((entry_hash, True))
            todo += [(kid, False) for kid in self._children.get(entry_hash, ())]
        return spans

    def equivocations(self) -> tuple[tuple[str, str, tuple[str, ...]], ...]:
        """(author, parent, sorted hashes) for each parent with 2+ children by one author.

        Flagged in the UI; nothing is dropped for it here.
        """
        found = []
        for parent, kids in sorted(self._children.items()):
            by_author: dict[str, list[str]] = defaultdict(list)
            for kid in kids:
                by_author[self.entries[kid].author].append(kid)
            found.extend(
                (author, parent, tuple(hashes))
                for author, hashes in sorted(by_author.items())
                if len(hashes) > 1
            )
        return tuple(found)
