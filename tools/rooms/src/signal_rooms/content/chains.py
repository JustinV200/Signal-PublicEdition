"""All stored content items of a room, indexed by hash, by (author, aseq) and by `aprev`.

Part of content/. Pure in-memory lookups; the judge and the store both read it.
"""

from bisect import bisect_left, insort
from collections import defaultdict

from signal_rooms.signing import SignedRecord


class ItemIndex:
    """Items by hash, plus each author's items by sequence number and each item's followers."""

    def __init__(self) -> None:
        self._items: dict[str, SignedRecord] = {}
        self._slots: dict[tuple[str, int], set[str]] = defaultdict(set)
        self._followers: dict[str, set[str]] = defaultdict(set)  # aprev -> items naming it
        self._by_author: dict[str, list[tuple[int, str]]] = defaultdict(list)  # sorted

    def add(self, record: SignedRecord) -> None:
        """Index an item (adding it twice changes nothing)."""
        if record.hash in self._items:
            return
        aseq = record.body["aseq"]
        self._items[record.hash] = record
        self._slots[record.author, aseq].add(record.hash)
        insort(self._by_author[record.author], (aseq, record.hash))
        if record.body["aprev"] is not None:
            self._followers[record.body["aprev"]].add(record.hash)

    def discard(self, item_hash: str) -> None:
        """Forget an item (a tentatively added one that was refused)."""
        record = self._items.pop(item_hash, None)
        if record is None:
            return
        aseq = record.body["aseq"]
        self._slots[record.author, aseq].discard(item_hash)
        self._by_author[record.author].remove((aseq, item_hash))
        if record.body["aprev"] is not None:
            self._followers[record.body["aprev"]].discard(item_hash)

    def slot_hashes(self) -> list[tuple[str, int]]:
        """Every (author, aseq) that holds two or more items."""
        return [slot for slot, hashes in self._slots.items() if len(hashes) > 1]

    def get(self, item_hash: str) -> SignedRecord | None:
        """The item with this hash, or None."""
        return self._items.get(item_hash)

    def items(self) -> list[SignedRecord]:
        """Every item, sorted by (author, aseq, hash)."""
        return [r for a in sorted(self._by_author) for r in self.of_author(a)]

    def of_author(self, author: str, min_aseq: int = 0) -> list[SignedRecord]:
        """The author's items with aseq >= `min_aseq`, sorted by (aseq, hash)."""
        keys = self._by_author.get(author, [])
        return [self._items[h] for _, h in keys[bisect_left(keys, (min_aseq, "")) :]]

    def hashes_at(self, author: str, aseq: int) -> tuple[str, ...]:
        """Hashes of the author's items with this sequence number, sorted (2+ is a fork)."""
        return tuple(sorted(self._slots.get((author, aseq), ())))

    def followers(self, item_hash: str) -> frozenset[str]:
        """Hashes of the stored items whose `aprev` is `item_hash`."""
        return frozenset(self._followers.get(item_hash, ()))

    def authors(self) -> list[str]:
        """Every author with an item, sorted."""
        return sorted(a for a, keys in self._by_author.items() if keys)

    def last_of(self, author: str) -> SignedRecord | None:
        """The author's item with the highest aseq (the lowest hash among equals)."""
        keys = self._by_author.get(author)
        if not keys:
            return None
        return self._items[keys[bisect_left(keys, (keys[-1][0], ""))][1]]

    def on_chain(self, tip: str, target: str) -> bool | None:
        """Whether `target` is `tip` or reachable from it through `aprev` links.

        None when a link is missing (the answer isn't known yet); False once the walk reaches
        the target's sequence number without meeting it, or the chain's start.
        """
        goal = self._items[target].body["aseq"]
        current = tip
        while True:
            if current == target:
                return True
            record = self._items.get(current)
            if record is None:
                return None
            if record.body["aseq"] <= goal or record.body["aprev"] is None:
                return False
            current = record.body["aprev"]
