"""OpenRoom: one room's log, items and current view, loaded from its folder.

Part of sync/rooms. The log lives in `<room folder>/log/<hash>.json` and the items in
`<room folder>/log/items/<hash>.json` (spec 9). Every public method takes the room's lock, so the
inbox thread, the ticker thread and the posting API never see half an update.
"""

import logging
import threading
from collections.abc import Collection
from functools import partial
from pathlib import Path
from typing import Any, Literal, NamedTuple

from signal_rooms.content import (
    ContentStore,
    ContentStoreError,
    ItemError,
    LogView,
    Received,
    RoomItems,
    open_bundle,
)
from signal_rooms.log import LOG_KIND, LogStore, LogStoreError
from signal_rooms.log.recovery import ROOM_RULES
from signal_rooms.log.rules import effective_mode
from signal_rooms.log.rules.state import STATUS_PENDING
from signal_rooms.signing import SignedRecord, verify_record
from signal_rooms.store import RestoreHold, RoomEntry
from signal_rooms.sync.drops import allows
from signal_rooms.sync.peers import Peer, room_peers
from signal_rooms.sync.rooms.entry_gate import GateRoom, Vetted, vet_entries

logger = logging.getLogger(__name__)

MAX_TIPS = 64  # shortcut: a log with more fork tips advertises 64; the rest arrive as ancestors
MAX_ITEM_HEADS = 1024


class ItemsResult(NamedTuple):
    """What `receive_items` did: counts, the verdicts that flipped, and each author's top aseq."""

    added: int
    bad: int
    gained: frozenset[str]
    lost: frozenset[str]
    tops: dict[str, int]


class OpenRoom:
    """One room's stores and replayed view."""

    def __init__(self, entry: RoomEntry, own_key: str, hold: RestoreHold | None = None) -> None:
        self.hold = hold  # None only for a room opened to be read
        self.room_id = entry.room_id
        self.folder = entry.folder
        self.dm = entry.dm is not None  # a direct message: left out of RoomSet.all() by default
        self.index_status = entry.status  # rooms.json's word; content waits for "member" (D8)
        self.own_key = own_key
        self.lock = threading.RLock()
        log_dir = Path(entry.folder) / "log"
        self._verify = partial(verify_record, kind=LOG_KIND)
        self.log = LogStore(log_dir, self.room_id, self._verify)
        self.items = RoomItems(ContentStore(log_dir / "items", self.room_id))
        self.view = LogView.from_store(self.log, ROOM_RULES)
        self.unread: frozenset[str] = frozenset()  # entry hashes whose files `load` skipped
        self.peers: dict[str, Peer] = {}
        # (item hash, peer node) -> when we last asked that peer for the item's fields
        self.asked: dict[tuple[str, str], float] = {}

    def load(self) -> None:
        """Read the stored log and items and build the first view.

        Raises:
            OSError: a folder couldn't be read.
        """
        with self.lock:
            # Each skipped line starts with the file name, `<hash>.json`. These entries may still
            # arrive from a member, and until then nobody may judge the log as complete.
            self.unread = frozenset(line[:64] for line in self.log.load())
            self.items.store.load()
            self.refresh()

    def refresh(self) -> tuple[frozenset[str], frozenset[str]]:
        """Rebuild the view and peers after the log changed; re-judge the items.

        Returns (newly accepted, newly not accepted) item hashes. Items that came back (a voiding
        rotate) are fetched again at once, and a change of our own mode clears what we remember
        asking for, so fields we may now hold are fetched on the next pull.
        """
        with self.lock:
            before = self.own_mode()
            self.view = LogView.from_store(self.log, ROOM_RULES)
            gained, lost = self.items.recheck(self.view)
            self.peers = room_peers(self.view, self.log)
            if self.own_mode() != before:
                self.asked.clear()
            self._forget_asked(gained)
            return gained, lost

    def add_entries(self, records: list[object], asked: Collection[str]) -> Vetted:
        """Store log entries a peer sent for the hashes `asked`.

        Returns what was stored (`records`), how many were bad, and the hashes skipped without
        an offense (see entry_gate.py: unasked or orphaned entries, and a never-seen key's entry
        other than a join, are bad; a departed key's entries past its cap, and joins nothing
        vouches for, are skipped).
        Duplicates count as neither.

        Raises:
            OSError: an entry couldn't be written.
        """
        with self.lock:
            vetted = vet_entries(records, asked, GateRoom(self.room_id, self.log), self._verify)
            stored: list[object] = []
            bad = vetted.bad
            for record in vetted.records:
                try:
                    if self.log.add(record) == "added":  # type: ignore[arg-type]
                        stored.append(record)
                except LogStoreError:
                    bad += 1
            if stored:
                self.refresh()
        return Vetted(stored, bad, vetted.skipped)

    def append(self, record: object) -> str:
        """Store one entry made on this install and return its hash.

        Raises:
            ValueError: the entry is malformed or badly signed (in words).
            OSError: it couldn't be written.
        """
        with self.lock:
            try:
                entry_hash = self._verify(record).hash  # type: ignore[arg-type]
                if self.log.add(record) == "added":  # type: ignore[arg-type]
                    self.refresh()
            except ValueError as error:
                raise ValueError(f"log entry refused: {error}") from error
            return entry_hash

    def receive_items(self, bundles: list[object]) -> ItemsResult:
        """Verify and judge item bundles from a peer; our own mode decides what content we keep.

        A type our mode doesn't allow is stored as a stub (the signed record, no fields), so the
        chain stays whole. `added` counts bundles that brought a new item or new fields.

        Raises:
            OSError: an item couldn't be written.
        """
        added = bad = 0
        gained: set[str] = set()
        lost: set[str] = set()
        tops: dict[str, int] = {}
        with self.lock:
            for bundle in bundles:
                try:
                    changed, received, record = self._receive_one(bundle)
                except (ItemError, ContentStoreError):
                    bad += 1
                    continue
                added += changed
                gained |= received.newly_accepted
                lost |= received.newly_not_accepted
                tops[record.author] = max(tops.get(record.author, 0), record.body["aseq"])
            self._forget_asked(gained)
        return ItemsResult(added, bad, frozenset(gained), frozenset(lost), tops)

    def _forget_asked(self, item_hashes: frozenset[str] | set[str]) -> None:
        """Ask again at once for these items (they came back after a voiding rotate)."""
        self.asked = {k: v for k, v in self.asked.items() if k[0] not in item_hashes}

    def _receive_one(self, bundle: object) -> tuple[int, Received, SignedRecord]:
        """Judge one bundle, stubbing a type we may not hold.

        Returns (1 if it changed the store else 0, the verdicts, the verified record).
        """
        record, _ = open_bundle(bundle)
        # shortcut: the bundle is verified here and again in receive(); fine at sync volumes.
        store = self.items.store
        had_item, had_fields = store.get(record.hash) is not None, store.fields(record.hash)
        if not allows(record.body["type"], self.own_mode()):
            bundle = {"record": bundle["record"]}  # type: ignore[index]
        received = self.items.receive(bundle, self.view)
        has_item = store.get(record.hash) is not None
        now_fields = store.fields(record.hash) is not None
        changed = has_item and (not had_item or (now_fields and had_fields is None))
        return int(changed), received, record

    def own_status(self) -> Literal["member", "pending", "kicked", "out"]:
        """What we are in this room now."""
        with self.lock:
            if self.view.room_id is None:
                return "out"
            state = self.view.current()
            if self.own_key in state.members:
                return "member"
            if self.own_key in state.kicked:
                return "kicked"
            pending = any(
                r.joiner == self.own_key and r.status == STATUS_PENDING
                for r in state.requests.values()
            )
            return "pending" if pending else "out"

    def mode_of(self, key: str | None) -> str | None:
        """The mode `key` actually runs at, or None (not a member, or no create yet)."""
        with self.lock:
            if key is None or self.view.room_id is None:
                return None
            return effective_mode(self.view.current(), key)

    def own_mode(self) -> str | None:
        """Our own effective mode, or None while we aren't a member."""
        return self.mode_of(self.own_key)

    @property
    def ended(self) -> bool:
        """Whether the room has ended (the log keeps flowing, content stops)."""
        with self.lock:
            return self.view.room_id is not None and self.view.current().ended

    def other_members(self) -> frozenset[str]:
        """The members our log shows now, without us."""
        with self.lock:
            if self.view.room_id is None:
                return frozenset()
            return frozenset(self.view.current().members) - {self.own_key}

    def is_held(self) -> bool:
        """Whether a restore still keeps us from signing anything numbered here. A room where we
        are alone isn't held: nobody can hold something of ours that we lack. Nor is one we
        aren't a member of, so we can ask to join again; it is held once we are back in."""
        if self.hold is None or self.own_status() != "member" or not self.other_members():
            return False
        return not self.hold.is_released(self.room_id)

    def held_words(self) -> str | None:
        """Why the restore hold keeps us from posting here, for the user; None when it doesn't."""
        return self.hold.words(self.room_id) if self.hold and self.is_held() else None

    def content_open(self) -> bool:
        """Whether content flows now: we are a member and the room hasn't ended."""
        with self.lock:
            return self.own_status() == "member" and not self.ended

    def tips(self) -> list[str]:
        """Our log tips for `heads`: the replayed head first, then the other tips, at most 64."""
        with self.lock:
            heads = self.log.heads()
            first = [self.view.head] if self.view.head else []
            return (first + [h for h in heads if h not in first])[:MAX_TIPS]

    def item_heads(self, limit: int = MAX_ITEM_HEADS) -> list[dict[str, Any]]:
        """Each author's last item `{author, aseq, hash}`, sorted by author, cut to `limit`."""
        with self.lock:
            return sorted(self.items.store.heads(), key=lambda h: h["author"])[:limit]

    def own_item_head(self) -> list[dict[str, Any]]:
        """Our own last item as a one-row list for `notify` (empty if we posted nothing)."""
        return [h for h in self.item_heads() if h["author"] == self.own_key]

    def summary(self) -> dict[str, Any]:
        """Local facts for the status route."""
        with self.lock:
            return {
                "room": self.room_id,
                "head": self.view.head,
                "entries": len(self.log.hashes()),
                "items": len(self.items.store.index.items()),
                "accepted": len(self.items.accepted_records()),
                "own_status": self.own_status(),
                "own_mode": self.own_mode(),
            }
