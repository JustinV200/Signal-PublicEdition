"""The verdict ledger: every stored item's verdict, plus the counts that cap what we keep.

Part of content/. A receiver keeps waiting and plainly refused items so storage doesn't depend on
arrival order, which makes them a flooding risk: new keys are free. So the ledger caps them per
author and, room-wide, for strangers (authors who aren't members now).
It also drops what can't matter after the log changes (see `purge`).
"""

from collections import Counter

from signal_rooms.content.judge import ACCEPT, PENDING, REJECT, Verdict
from signal_rooms.content.log_view import LogView
from signal_rooms.content.store import ContentStore
from signal_rooms.signing import SignedRecord

MAX_PENDING_PER_AUTHOR = 64  # waiting or refused items kept per author
# Room-wide cap on kept waiting or refused items whose author isn't a member now: new keys are
# free, so a per-author cap alone isn't enough.
MAX_HELD_STRANGERS = 256
FORK_KEEP = 2  # items kept per (author, aseq) slot: enough to show an equivocation


def is_held(verdict: Verdict) -> bool:
    """Waiting, or refused for a reason other than a gate or poison: the kept items an author
    could flood us with (gate and poisoned ones are bounded by the chain itself)."""
    return verdict.status == PENDING or (
        verdict.status == REJECT and not (verdict.poisoned or verdict.gate)
    )


def _rank(verdict: Verdict) -> int:
    """How much a slot's item matters when trimming: lower is kept first."""
    if verdict.status == ACCEPT:
        return 0
    if verdict.status == PENDING:
        return 1
    return 3 if is_held(verdict) else 2


def _is_stranger(item: SignedRecord, view: LogView) -> bool:
    """Whether the author isn't a member now. Members stay bounded by the per-author cap, so a
    flood of fake-head items from fresh keys can never crowd out a member's own item."""
    return not view.has_member(item.author)


class Ledger:
    """Verdicts by item hash, with the held-item counts."""

    def __init__(self, store: ContentStore) -> None:
        self._store = store
        self.verdicts: dict[str, Verdict] = {}
        self._held: Counter[str] = Counter()  # author -> kept waiting or refused items
        self._strangers: set[str] = set()  # held items of non-members

    def reset(self) -> None:
        """Forget every verdict (a full recheck is about to set them again)."""
        self.verdicts, self._held, self._strangers = {}, Counter(), set()

    def over_cap(self, item: SignedRecord, verdict: Verdict, view: LogView) -> bool:
        """Whether keeping this waiting or refused item would pass a cap."""
        if not is_held(verdict):
            return False
        if self._held[item.author] >= MAX_PENDING_PER_AUTHOR:
            return True
        return _is_stranger(item, view) and len(self._strangers) >= MAX_HELD_STRANGERS

    def apply(self, item: SignedRecord, verdict: Verdict, view: LogView) -> None:
        """Record a verdict and its counts. Content already held stays on disk: a later log entry
        may accept the item again, and `RoomItems.served` hides a refused one from peers."""
        old = self.verdicts.get(item.hash)
        self._held[item.author] += is_held(verdict) - (old is not None and is_held(old))
        self.verdicts[item.hash] = verdict
        if is_held(verdict) and _is_stranger(item, view):
            self._strangers.add(item.hash)
        else:
            self._strangers.discard(item.hash)

    def _forget(self, item: SignedRecord) -> None:
        """Drop an item from the verdicts, the counts and the disk."""
        old = self.verdicts.pop(item.hash, None)
        self._held[item.author] -= old is not None and is_held(old)
        self._strangers.discard(item.hash)
        self._store.remove(item.hash)

    def purge(self) -> None:
        """After a recheck, drop what can't matter: unfit items, and forks past `FORK_KEEP`.

        Within a slot the items that matter rank first (accepted, which includes everything on a
        kick's recorded chain, then waiting, then poisoned or gate-refused, then plainly
        refused), and only then the lowest hash, so a recorded item is never the one cut.
        """
        index = self._store.index
        for item in index.items():
            if self.verdicts[item.hash].unfit:
                self._forget(item)
        for author, aseq in index.slot_hashes():
            slot = [r for h in index.hashes_at(author, aseq) if (r := index.get(h))]
            slot.sort(key=lambda r: (_rank(self.verdicts[r.hash]), r.hash))
            for extra in slot[FORK_KEEP:]:
                self._forget(extra)
