"""The room's content items and their verdicts: receive, re-check, post, and what a kick records.

Part of content/. Receivers enforce (spec 7.7): every signature-valid item that could matter is
kept (accepted or waiting items with their fields, refused ones as stubs), so what a replica
stores doesn't depend on arrival order. Verdicts are recomputed whenever the log changes. The
verdict bookkeeping and its caps live in ledger.py.
"""

from collections.abc import Mapping
from typing import Any, NamedTuple

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signal_rooms.content.item import item_bundle, open_bundle
from signal_rooms.content.judge import ACCEPT, PENDING, REJECT, Verdict, judge_all, judge_one
from signal_rooms.content.ledger import MAX_HELD_STRANGERS, MAX_PENDING_PER_AUTHOR, Ledger
from signal_rooms.content.log_view import LogView
from signal_rooms.content.posting import cutoff_for, post_item
from signal_rooms.content.store import ContentStore, ContentStoreError
from signal_rooms.signing import SignedRecord

__all__ = ["MAX_HELD_STRANGERS", "MAX_PENDING_PER_AUTHOR", "Received", "RoomItems"]

_TOO_MANY = Verdict(REJECT, "too many waiting or refused items")


class Received(NamedTuple):
    """What `receive` found: the item's verdict, and the verdicts it flipped (itself included)."""

    verdict: Verdict
    newly_accepted: frozenset[str]
    newly_not_accepted: frozenset[str]


_NO_CHANGE: tuple[frozenset[str], frozenset[str]] = (frozenset(), frozenset())


class RoomItems:
    """The items of one room plus their current verdicts."""

    def __init__(self, store: ContentStore) -> None:
        """Wrap a store; call `recheck` after `store.load()` to get the first verdicts."""
        self._store = store
        self._ledger = Ledger(store)

    def verdict(self, item_hash: str) -> Verdict | None:
        """The item's last verdict, or None for an unknown item."""
        return self._ledger.verdicts.get(item_hash)

    def receive(self, bundle: object, view: LogView) -> Received:
        """Verify and judge a received item bundle; keep it if it can matter.

        Returns the verdict plus the item hashes it flipped to or from accepted (a rollback of
        file versions reads the second set). An item that fails its own head's checks (an
        unfit item) or would pass a cap isn't kept.

        Raises:
            ItemError: the bundle is malformed, badly signed or its fields don't match.
            ContentStoreError: it belongs to another room.
            OSError: a kept item couldn't be written.
        """
        item, fields = open_bundle(bundle)
        index = self._store.index
        if index.get(item.hash) is not None:
            return Received(self._known(item, fields, bundle), *_NO_CHANGE)
        index.add(item)  # tentatively, so it counts as a fork partner while judged
        verdict = judge_one(item, index, view, self._ledger.verdicts)
        if verdict.unfit or self._ledger.over_cap(item, verdict, view):
            index.discard(item.hash)
            return Received(verdict if verdict.unfit else _TOO_MANY, *_NO_CHANGE)
        # Content is kept only for items that are or may become accepted.
        may_count = verdict.status == ACCEPT or (
            verdict.status == PENDING and view.has_member(item.author)
        )
        keep = fields if may_count else None
        try:
            self._store.add(item_bundle(item, keep))
        except (OSError, ContentStoreError):
            index.discard(item.hash)
            raise
        gained, lost = self._settle(item, verdict, view)
        return Received(self._ledger.verdicts[item.hash], gained, lost)

    def _known(self, item: SignedRecord, fields: dict | None, bundle: object) -> Verdict:
        """A repeat: fill in missing fields for an item that can still use them."""
        verdict = self._ledger.verdicts.get(item.hash) or Verdict(PENDING, "not judged yet")
        if fields is not None and verdict.status in (ACCEPT, PENDING):
            self._store.add(bundle)
        return verdict

    def _settle(
        self, item: SignedRecord, verdict: Verdict, view: LogView
    ) -> tuple[frozenset[str], frozenset[str]]:
        """Store the new item's verdict; re-judge what it can change.

        Other items change if they follow it (aprev), share its sequence number (a fork), or
        wait on a cut-off that this item (the kick's recorded last item) completes: then the
        whole admission is re-judged from aseq 0. Returns (newly accepted, newly not accepted).
        """
        index, aseq = self._store.index, item.body["aseq"]
        epoch = view.epoch(item.body["head"], item.author)
        ended = epoch is not None and view.epoch_cutoff(item.author, epoch) is not None
        batch = {item.hash: verdict}
        if ended or index.followers(item.hash) or len(index.hashes_at(item.author, aseq)) > 1:
            batch = judge_all(index, view, item.author, 0 if ended else aseq, self._ledger.verdicts)
        gained, lost = set(), set()
        for item_hash, new in batch.items():
            record, old = index.get(item_hash), self._ledger.verdicts.get(item_hash)
            assert record is not None
            was, now = old is not None and old.status == ACCEPT, new.status == ACCEPT
            if now and not was:
                gained.add(item_hash)
            elif was and not now:
                lost.add(item_hash)
            self._ledger.apply(record, new, view)
        return frozenset(gained), frozenset(lost)

    def recheck(self, view: LogView) -> tuple[frozenset[str], frozenset[str]]:
        """Judge every stored item again after the log changed.

        Items that now fail their own head's checks are deleted, and forks past two per slot.

        Returns:
            (newly accepted, newly not accepted) item hashes. A rollback of file versions
            reads the second set; a re-fetch after a voiding rotate reads the first.
        """
        index = self._store.index
        before = {h for h, v in self._ledger.verdicts.items() if v.status == ACCEPT}
        fresh = judge_all(index, view)
        self._ledger.reset()
        for item_hash, verdict in fresh.items():
            record = index.get(item_hash)
            assert record is not None
            self._ledger.apply(record, verdict, view)
        self._ledger.purge()
        now = {h for h, v in fresh.items() if v.status == ACCEPT}
        return frozenset(now - before), frozenset(before - now)

    def missing_fields(self) -> list[str]:
        """Hashes of accepted or waiting items whose content we don't hold (sorted).

        U13a re-fetches these by hash from other peers, and again on a mode or opt-in change.
        """
        verdicts = self._ledger.verdicts
        waiting = (h for h, v in verdicts.items() if v.status in (ACCEPT, PENDING))
        return sorted(h for h in waiting if self._store.fields(h) is None)

    def missing_links(self) -> list[str]:
        """Hashes of previous items (`aprev`) that waiting items name but we don't hold (sorted).

        U13a fetches these by hash from other peers; it covers a new joiner whose join hasn't
        synced yet.
        """
        index = self._store.index
        waiting = (index.get(h) for h, v in self._ledger.verdicts.items() if v.status == PENDING)
        wanted = {r.body["aprev"] for r in waiting if r is not None and r.body["aprev"]}
        return sorted(h for h in wanted if index.get(h) is None)

    def served(self, bundle: dict[str, Any], item_hash: str) -> dict[str, Any]:
        """`bundle` as peers may get it: a refused item goes out as a stub, though we keep its
        content in case a later log entry accepts it again."""
        verdict = self._ledger.verdicts.get(item_hash)
        if verdict is not None and verdict.status == REJECT:
            return {"record": bundle["record"]}
        return bundle

    def accepted_records(self) -> list[SignedRecord]:
        """Every item with an ACCEPT verdict, with or without content."""
        verdicts = self._ledger.verdicts
        records = [self._store.get(h) for h, v in verdicts.items() if v.status == ACCEPT]
        return [r for r in records if r is not None]

    def accepted(self) -> list[SignedRecord]:
        """Accepted items whose content we hold (not stubs), ordered by ts, author, aseq."""
        held = [r for r in self.accepted_records() if self._store.fields(r.hash) is not None]
        return sorted(held, key=lambda r: (r.body["ts"], r.author, r.body["aseq"]))

    @property
    def store(self) -> ContentStore:
        """The store the items live in."""
        return self._store

    def post(
        self,
        key: Ed25519PrivateKey,
        view: LogView,
        item_type: str,
        fields: Mapping[str, Any],
        endpoint: str,
        ts: int,
    ) -> SignedRecord:
        """Sign, store and judge a new item of our own from device `endpoint` at unix time `ts`.

        Raises:
            ItemError: the item can't be built, or the room wouldn't accept it.
        """
        return post_item(self, key, view, (item_type, fields), (endpoint, ts))

    def kick_cutoff(self, view: LogView, author: str) -> tuple[int | None, str | None]:
        """(last_aseq, last_item): the author's last accepted item of this admission, for the
        kick, leave and rotate entries; (None, None) when there is none."""
        return cutoff_for(self, view, author)
