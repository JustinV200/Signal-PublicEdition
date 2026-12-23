"""One ordering pass over the tree, for a fixed set of banned (voided) entries.

Entries become "ready" once their parent is placed or dropped (drops are transparent: the
children are re-checked at their own place). Each round every ready entry is checked against
the current state and the best passing one is placed; the rest wait for a later place.
"""

from collections.abc import Hashable, Mapping
from dataclasses import dataclass, field, replace
from heapq import heappop, heappush
from typing import Generic

from signal_rooms.log.order.anchors import ROTATE_OP, Anchors, descendant_authors
from signal_rooms.log.order.graph import Entry, LogGraph
from signal_rooms.log.order.places import Places
from signal_rooms.log.order.rule_api import Rank, Rules, StateT

VOIDED = "voided by a rotate"
TIER_ROTATE, TIER_RECOVERED, TIER_ANCHORED, TIER_PLAIN = 0, 1, 2, 3


@dataclass(frozen=True)
class WalkResult(Generic[StateT]):  # noqa: UP046 (plan fixes this shape)
    """What one pass produced."""

    order: tuple[str, ...]
    state: StateT
    states: Mapping[str, StateT]  # state AFTER each placed entry
    dropped: Mapping[str, str]  # hash -> reason
    visited: frozenset[str]  # placed or dropped


def _pick(rules: Rules[StateT], state: StateT, candidates: list[Entry], anchors: Anchors) -> Entry:
    """The candidate to place: rotate, rotate-anchored, anchored, then rank, then lowest hash.

    Rotate-anchored: the current recovery key built a (non-banned) rotate on it. Spec: every
    old-key entry after the rotate's parent is rejected even if later entries built on it, so
    the rotate's own chain must be placed ahead of any rival, however anchored.
    Anchored: another author who is an authority built on the entry, so a late entry can't
    displace it. Banned entries and the entry's own author never anchor (see anchors.py).
    """

    def sort_key(entry: Entry) -> tuple[int, Rank, str]:
        if entry.op == ROTATE_OP:
            tier = TIER_ROTATE
        elif any(rules.is_recovery(state, a) for a in anchors.rotate_authors[entry.hash]):
            tier = TIER_RECOVERED
        else:
            others = anchors.authors[entry.hash] - {entry.author}
            anchored = any(rules.is_authority(state, a) for a in others)
            tier = TIER_ANCHORED if anchored else TIER_PLAIN
        return (tier, rules.rank(state, entry), entry.hash)

    if len(candidates) == 1:  # nothing to choose: skip the anchoring scan
        return candidates[0]
    return min(candidates, key=sort_key)


LEAVE_OP = "leave"  # never dropped as a conflict: see _conflict


def _conflict(rules: Rules[StateT], entry: Entry, latest: Mapping[str, str]) -> str | None:
    """A reason if the latest placed same-subject entry is one the author couldn't have seen.

    The latest has the highest mark, so seeing it means seeing every earlier one. What the entry
    sits on it saw, whatever its mark says: below a refused entry it is in play before its parent
    is placed (open_refused), and then its mark is still from before that. A leave never
    conflicts: whatever its author hadn't seen (a reinstate, a promotion), they still want to go.
    """
    if entry.op == LEAVE_OP:
        return None
    subject = rules.subject(entry)
    earlier = latest.get(subject) if subject is not None else None
    if earlier is not None and not (entry.sits_on(earlier) or entry.saw(earlier)):
        return f"conflicts with {earlier}"
    return None


@dataclass
class _Walk(Generic[StateT]):  # noqa: UP046
    """Mutable bookkeeping of one pass; only `walk` creates it."""

    graph: LogGraph
    rules: Rules[StateT]
    banned: frozenset[str]
    state: StateT
    view: dict[str, Entry]
    places: Places
    ready: set[str]
    order: list[str] = field(default_factory=list)
    states: dict[str, StateT] = field(default_factory=dict)
    dropped: dict[str, str] = field(default_factory=dict)
    latest: dict[str, str] = field(default_factory=dict)  # subject -> latest placed entry
    visited: set[str] = field(default_factory=set)
    opened: set[str] = field(default_factory=set)  # refused so far; what links to them is in play
    # Entries that failed `check`, set aside until `roles_key` changes (or nothing else is left).
    parked: dict[str, str] = field(default_factory=dict)
    parked_key: Hashable = None
    # subject -> author -> min-heap of (seq, hash): lets a place wake only the entries it hits.
    parked_by_subject: dict[str, dict[str, list[tuple[int, str]]]] = field(default_factory=dict)

    def unpark_if_roles_changed(self) -> None:
        """Put parked entries back in play when the roles they were checked against changed."""
        key = self.rules.roles_key(self.state)
        if key != self.parked_key:
            self.ready |= self.parked.keys()
            self.clear_parked()
            self.parked_key = key

    def clear_parked(self) -> None:
        """Forget every parked entry (they were put back in play or dropped)."""
        self.parked.clear()
        self.parked_by_subject.clear()

    def finish(self, entry_hash: str, is_placed: bool) -> None:
        """Mark an entry visited (placed or dropped) and make its children ready."""
        if is_placed:
            self.places.place(entry_hash)
        else:
            self.places.drop(entry_hash, self.view[entry_hash].parent)
        self.ready.discard(entry_hash)
        self.visited.add(entry_hash)
        self._ready_links(entry_hash)

    def _ready_links(self, entry_hash: str) -> None:
        """Make ready each child or namer of `entry_hash` that waits for nothing else."""
        nexts = (*self.graph.children(entry_hash), *self.graph.namers(entry_hash))
        self.ready.update(h for h in nexts if self._is_open(self.view[h]))

    def _is_open(self, entry: Entry) -> bool:
        """Whether `entry` comes into play now: its parent and every held entry it names were
        visited or refused so far, since a use of the recovery code comes after what it names."""
        if entry.hash in self.visited or entry.hash in self.parked:
            return False
        links = (entry.parent, *(h for h in entry.beside if h in self.graph.entries))
        return all(h in self.visited or h in self.opened for h in links)

    def open_refused(self) -> bool:
        """Put what links to newly refused entries in play: a refused entry waits, but doesn't
        hold back what was built on it or names it. True iff there were any. A use of the holder's
        recovery code does hold it back: the old owner would slip in what undoes it."""
        holder = self.rules.holder(self.state)
        refused = self.parked.keys() - self.opened
        new = sorted(h for h in refused if not self.rules.uses_code(self.view[h], holder))
        for h in new:
            self.opened.add(h)
            self.places.drop(h, self.view[h].parent)
            self._ready_links(h)
        return bool(new)

    def scan(self) -> tuple[list[Entry], dict[str, str]]:
        """Check every ready entry: (candidates, drops by ban or conflict).

        Entries failing `check` move from `ready` to `parked`.
        """
        candidates: list[Entry] = []
        drops: dict[str, str] = {}
        for h in sorted(self.ready):
            entry = self.view[h]
            reason = VOIDED if h in self.banned else _conflict(self.rules, entry, self.latest)
            if reason is None:
                reason = self.rules.check(self.state, entry)
                if reason is None:
                    candidates.append(entry)
                else:
                    self.parked[h] = reason
                    subject = self.rules.subject(entry)
                    if subject is not None:
                        group = self.parked_by_subject.setdefault(subject, {})
                        heappush(group.setdefault(entry.author, []), (entry.body["seq"], h))
            else:
                drops[h] = reason
        self.ready -= self.parked.keys()
        return candidates, drops

    def without_early_uses(self, candidates: list[Entry]) -> list[Entry]:
        """`candidates` less each use of the holder's code with another candidate under what it
        sits on or names: one refused before (a promotion of someone not in yet) may count now."""
        holder, above = self.rules.holder(self.state), self.graph.is_above

        def is_early(use: Entry) -> bool:
            links = [h for h in (use.parent, *use.beside) if h in self.graph.entries]
            others = [c.hash for c in candidates if c is not use]
            return any(link == h or above(link, h) for link in links for h in others)

        return [c for c in candidates if not (self.rules.uses_code(c, holder) and is_early(c))]

    def _wake_conflicting(self, subject: str, chosen: Entry) -> None:
        """Re-ready parked same-subject entries that now conflict with the placed `chosen`.

        A parked entry sees `chosen` only if its author wrote it with a higher seq; those stay
        parked untouched. Everyone else needs the conflict check, which drops all but those that
        sit on `chosen`.
        """
        groups = self.parked_by_subject.get(subject, {})
        for author in list(groups):
            heap = groups[author]
            while heap and (author != chosen.author or heap[0][0] <= chosen.body["seq"]):
                _, h = heappop(heap)
                del self.parked[h]
                self.ready.add(h)
            if not heap:
                del groups[author]

    def place(self, chosen: Entry) -> None:
        """Apply the chosen entry to the state and record it as placed."""
        self.state = self.rules.apply(self.state, chosen)
        self.order.append(chosen.hash)
        self.states[chosen.hash] = self.state
        subject = self.rules.subject(chosen)
        if subject is not None:
            self.latest[subject] = chosen.hash
            self._wake_conflicting(subject, chosen)
        self.finish(chosen.hash, True)


def walk(graph: LogGraph, rules: Rules[StateT], banned: frozenset[str]) -> WalkResult[StateT]:
    """Order the tree once, never placing `banned` entries. Needs `graph.root` to be set."""
    root = graph.root
    if root is None:
        raise ValueError("walk needs a root")
    places = Places()
    view = {h: replace(e, places=places) for h, e in graph.entries.items()}
    run = _Walk(graph, rules, banned, rules.empty(root), view, places, {root})
    holder, anchors = None, Anchors({}, {})
    run.parked_key = rules.roles_key(run.state)
    while run.ready or run.parked:
        run.unpark_if_roles_changed()
        candidates, drops = run.scan()
        for h, reason in drops.items():
            run.dropped[h] = reason
            run.finish(h, False)
        if run.open_refused() or drops:
            continue  # look at what they held back before anything is placed
        # Only a choice needs the anchors. Another holder's removals count from their hand-over on.
        if len(candidates) > 1 and (now := rules.holder(run.state)) != holder:
            holder, anchors = now, descendant_authors(graph, banned, rules, now)
        if candidates:
            candidates = run.without_early_uses(candidates)
            run.place(_pick(rules, run.state, candidates, anchors))
        else:
            # Nothing to place, and nothing newly in play: every parked entry is dropped.
            for h, reason in sorted(run.parked.items()):
                run.dropped[h] = f"check: {reason}"
                run.finish(h, False)
            run.clear_parked()
    return WalkResult(
        tuple(run.order),
        run.state,
        run.states,
        run.dropped,
        frozenset(run.visited),
    )
