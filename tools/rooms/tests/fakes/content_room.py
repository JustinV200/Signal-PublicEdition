"""A room with real Ed25519 member keys for content tests: stub-signed log, real signed items.

Log entries are built with `DagBuilder` and the real `RoomRules`; items are signed for real.
`view()` replays the log so far. Every entry sits on one linear chain.
"""

import threading
from types import SimpleNamespace

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fakes.fake_rules import DagBuilder
from fakes.rules_script import FAKE_HOOKS, NODE, RECOVERY, RECOVERY2, defaults, recovery_key

from signal_rooms.content import ItemHeader, LogView, item_bundle, sign_item
from signal_rooms.log.order import replay
from signal_rooms.log.rules import RoomRules
from signal_rooms.signing import SignedRecord


def pub(key: Ed25519PrivateKey) -> str:
    """The key's public half as 64 hex (a member's identity)."""
    return key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


class ContentRoom:
    """OWNER's room; `owner`, `a`, `b` are real keys. Only the owner and joined members post."""

    def __init__(self, mode: str = "full_trust") -> None:
        self.owner, self.a, self.b = (Ed25519PrivateKey.generate() for _ in range(3))
        self.log = DagBuilder()
        self.fields: dict[str, dict] = {}  # type fields of each item made, by hash
        self.room = self.head = self.log.add(
            pub(self.owner),
            "create",
            None,
            name="Room",
            mode=mode,
            endpoint=NODE,
            recovery_key=recovery_key(RECOVERY),
        )
        self.code = self._add(self.owner, "code_create", **defaults("code_create", 1))

    def _add(self, key: Ed25519PrivateKey | str, op: str, **fields) -> str:
        author = key if isinstance(key, str) else pub(key)
        self.head = self.log.add(author, op, self.head, **fields)
        return self.head

    def join(self, key: Ed25519PrivateKey) -> None:
        """`key` joins with the standing code and the owner overrides."""
        request = self._add(key, "join_request", via=self.code, **defaults("join_request", 1))
        self._add(self.owner, "override", request=request)

    def opt_in(self, key: Ed25519PrivateKey, mode: str) -> None:
        """`key` raises its own mode."""
        self._add(key, "opt_in", mode=mode)

    def kick(self, key: Ed25519PrivateKey, last_aseq: int | None, last_item: str | None) -> None:
        """The owner kicks `key`, recording the last item they had of it."""
        self._add(self.owner, "kick", member=pub(key), last_aseq=last_aseq, last_item=last_item)

    def leave(self, key: Ed25519PrivateKey, last_aseq: int | None, last_item: str | None) -> None:
        """`key` leaves, recording its last item."""
        self._add(key, "leave", last_aseq=last_aseq, last_item=last_item)

    def rebind(self, key: Ed25519PrivateKey) -> None:
        """`key` binds its device again (a reinstated key has no bound device until it does)."""
        self._add(key, "device_rebind", endpoint=NODE)

    def reinstate(self, key: Ed25519PrivateKey) -> None:
        """The owner reverses a kick."""
        self._add(self.owner, "reinstate", member=pub(key))

    def clear(self) -> str:
        """The owner presses Clear; returns the entry's hash."""
        return self._add(self.owner, "clear")

    def open_room(self):
        """What `room_segments` reads of an OpenRoom: a lock, the view and the log."""
        records = {r.hash: r for r in self.log.verified()}
        log = SimpleNamespace(get=records.get)
        lock, view = threading.RLock(), self.view()
        return SimpleNamespace(
            lock=lock, view=view, log=log, is_held=lambda: False, held_words=lambda: None
        )

    def set_mode(self, mode: str) -> None:
        """The owner changes the room mode."""
        self._add(self.owner, "mode_change", mode=mode)

    def rotate(
        self,
        new: Ed25519PrivateKey,
        last_aseq: int | None,
        last_item: str | None,
        parent: str | None = None,
    ) -> None:
        """The recovery key rotates the owner key to `new` (`owner` is then the old key).

        `parent` branches the rotate off an earlier entry, so it voids what came after it.
        """
        fields = {"last_aseq": last_aseq, "last_item": last_item}
        head = self.head
        self.head = parent or head
        self._add(
            RECOVERY,
            "rotate_owner_key",
            new_key=pub(new),
            **fields,
            recovery_key=recovery_key(RECOVERY2),
        )
        if parent:  # the voided entries stay the log's linear head for later helper calls
            self.head = head

    def view(self) -> LogView:
        """The room as replayed from every entry so far."""
        records = self.log.verified()
        parents = {r.hash: r.body["parent"] for r in records}
        return LogView(replay(records, RoomRules(FAKE_HOOKS)), parents)

    def item(
        self,
        key: Ed25519PrivateKey,
        aseq: int,
        aprev: str | None,
        item_type: str = "chat",
        head: str | None = None,
        endpoint: str = NODE,
        **fields,
    ) -> SignedRecord:
        """A signed item by `key`; `head` defaults to the log head now."""
        header = ItemHeader(self.room, head or self.head, aseq, aprev, 1_000 + aseq, endpoint)
        fields = fields or {"text": "hi"}
        record = sign_item(key, header, item_type, fields)
        self.fields[record.hash] = fields
        return record

    def bundle(self, record: SignedRecord, stub: bool = False) -> dict:
        """The item as it travels: record plus fields (or the bare record for a stub)."""
        return item_bundle(record, None if stub else self.fields[record.hash])
