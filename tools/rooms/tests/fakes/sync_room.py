"""A room with real signatures and the real ROOM_RULES, for the sync tests and the live proof.

`RoomLog` builds one linear log (every entry signed by a real key, so the receiver's checks run
for real). `register` writes it into a state dir and rooms home like a joined room. No pytest
import: scripts/room_proof/scenario_sync.py uses this module too.
"""

import hashlib
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fakes.join_pass import PASS_PUB, pass_sig
from fakes.rules_script import CONFIRMED_MODE

from signal_rooms.log import LOG_KIND, EntryHeader, make_entry_body
from signal_rooms.log.recovery import derive_recovery_key, new_recovery, recovery_commit
from signal_rooms.owner_only import write_json_atomic
from signal_rooms.signing import record_hash, sign_record
from signal_rooms.store import RoomEntry, add_room

ZERO_HASH = "00" * 32
CODE_LIFE_S = 3600


@dataclass(frozen=True)
class Signer:
    """A member's identity key and the node id of its device."""

    key: Ed25519PrivateKey
    node: str

    @property
    def pub(self) -> str:
        """The identity public key as 64 hex."""
        return self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def node_id(index: int) -> str:
    """A made-up iroh node id, the same for the same `index`: a node id is a public key, and is
    checked as one (checks/keys.py)."""
    seed = hashlib.sha256(f"node {index}".encode()).digest()
    return Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes_raw().hex()


def new_signer(index: int) -> Signer:
    """A fresh identity key whose node id is `node_id(index)`."""
    return Signer(Ed25519PrivateKey.generate(), node_id(index))


def signer_of(install: Any) -> Signer:
    """The Signer of a fake or live install (`identity` with `identity_key`, `endpoint_id`)."""
    return Signer(install.identity.identity_key, install.identity.endpoint_id)


class RoomLog:
    """OWNER's room as one linear signed log; `join`, `kick` and friends append to it."""

    def __init__(
        self,
        owner: Signer,
        mode: str = "full_trust",
        name: str = "Sync room",
        now: int | None = None,
    ) -> None:
        self.owner, self.name = owner, name
        self.now = now if now is not None else int(time.time())
        self.entries: list[dict] = []
        self.head: str | None = None
        self.room: str | None = None
        self._seq: dict[str, int] = {}
        self.recovery_code = new_recovery().code  # what the owner would type to use the key
        self.recovery = derive_recovery_key(self.recovery_code)  # the current recovery key
        fields = {
            "name": name,
            "mode": mode,
            "recovery_key": recovery_commit(self.recovery),
            "endpoint": owner.node,
        }
        self.room = self._append(owner, "create", fields)
        self.code = self.add(
            owner, "code_create", code=hashlib.sha256(b"sync").hexdigest(),
            expires=self.now + CODE_LIFE_S, pass_key=PASS_PUB,
        )  # fmt: skip

    def _append(self, signer: Signer, op: str, fields: dict[str, Any]) -> str:
        seq = self._seq.get(signer.pub, 0) + 1
        self._seq[signer.pub] = seq
        header = EntryHeader(
            None if op == "create" else self.room, self.head, seq, self.now + len(self.entries)
        )
        record = sign_record(signer.key, LOG_KIND, make_entry_body(op, header, fields))
        self.entries.append(record.to_json())
        self.head = record.hash
        return record.hash

    def add(self, signer: Signer, op: str, **fields: Any) -> str:
        """Append an entry `signer` makes; returns its hash."""
        return self._append(signer, op, fields)

    def request_fields(
        self, signer: Signer, ts: int | None = None, endpoint: str | None = None
    ) -> dict:
        """join_request fields for the standing code, with a real pass naming `endpoint`.

        `ts` is the ts the entry will carry (default: the next `add`'s).
        """
        ts = self.now + len(self.entries) if ts is None else ts
        node = endpoint or signer.node
        sig = pass_sig(self.room, self.code, signer.pub, node, ts)
        return {
            "endpoint": node, "name": "Joiner", "summary": ZERO_HASH, "via": self.code,
            "mode": CONFIRMED_MODE, "pass_sig": sig,
        }  # fmt: skip

    def join(self, signer: Signer, approvers: list[Signer]) -> str:
        """`signer` asks to join with the standing code and every approver approves."""
        request = self.add(signer, "join_request", **self.request_fields(signer))
        for approver in approvers:
            self.add(approver, "approve", request=request)
        return request

    def kick(self, by: Signer, target: Signer) -> str:
        """`by` kicks `target` (no cut-off: it had posted nothing)."""
        return self.add(by, "kick", member=target.pub, last_aseq=None, last_item=None)

    def rotate(self, new_owner: Signer) -> str:
        """The recovery key moves ownership to `new_owner`'s key, committing a fresh one."""
        self.recovery_code = new_recovery().code
        next_key = derive_recovery_key(self.recovery_code)
        rotate = self.add(
            Signer(self.recovery, ""), "rotate_owner_key", new_key=new_owner.pub, last_aseq=None,
            last_item=None, recovery_key=recovery_commit(next_key),
        )  # fmt: skip
        self.recovery = next_key
        return rotate

    def set_mode(self, mode: str) -> str:
        """The owner changes the room mode."""
        return self.add(self.owner, "mode_change", mode=mode)

    def opt_in(self, signer: Signer, mode: str) -> str:
        """`signer` opts in to a higher mode (up to the room's)."""
        return self.add(signer, "opt_in", mode=mode)

    def end(self) -> str:
        """The owner ends the room."""
        return self.add(self.owner, "end")

    def records(self, upto: int | None = None) -> list[dict]:
        """The entries as wire records, the first `upto` of them if given."""
        return self.entries[:upto]


def register(state_dir: Path, home: Path, log: RoomLog, records: list[dict]) -> RoomEntry:
    """Write `records` into `<home>/<name>/log/` and add the room to `state_dir`'s index."""
    folder = home / log.name
    for record in records:
        write_json_atomic(folder / "log" / f"{record_hash(record)}.json", record, owner_only=False)
    assert log.room is not None
    entry = RoomEntry(log.room, log.name, str(folder), "member", log.now)
    add_room(state_dir, entry)
    return entry


def signed_entry(
    by: Signer, log: RoomLog, parent: str | None, seq: int, op: str, **fields: Any
) -> tuple[dict, str]:
    """(wire record, hash) of an entry `by` signs at `parent` off the log, dated after the log."""
    header = EntryHeader(log.room, parent, seq, log.now + 100 + seq)
    record = sign_record(by.key, LOG_KIND, make_entry_body(op, header, fields))
    return record.to_json(), record.hash
