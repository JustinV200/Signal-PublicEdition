"""The offer a joiner receives: the room's create entry and who to talk to, sealed under the PAKE.

Part of pairing/. The sealed plaintext also carries the join pass the host signed for the joiner
(log/rules/join_pass.py). `open_offer` doesn't trust the host: the create entry must be a
validly signed log `create` whose hash is the room id, so a host can't hand over a room it
doesn't have.
"""

import os
from dataclasses import dataclass
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from signal_rooms.checks import (
    MAX_SAFE_INT,
    CheckError,
    any_object,
    b64_field,
    check_object,
    hex_field,
    int_field,
    key_field,
    object_field,
)
from signal_rooms.log import LOG_KIND, EntryError, validate_entry
from signal_rooms.pairing.errors import PairingError
from signal_rooms.pairing.frames import GCM_TAG_BYTES, MAX_SEALED_BYTES, NONCE_BYTES
from signal_rooms.signing import RecordError, canonical_bytes, verify_record
from signal_rooms.wire import JsonError, loads_strict

AAD = b"signal-rooms pair payload v1"
VERSION = 1
MAX_OFFER_BYTES = MAX_SEALED_BYTES - GCM_TAG_BYTES
_HEX = hex_field()
_KEY = key_field()  # the host's identity and device keys
_FIELDS = {
    "v": lambda v: None if type(v) is int and v == VERSION else "must be 1",
    "room": _HEX,
    "create": any_object(),
    "code_entry": _HEX,
    "inviter_node": _KEY,
    "inviter_identity": _KEY,
    "pass": object_field({"ts": int_field(), "sig": b64_field(64, exact_bytes=64)}),
}
WORST_CASE_PASS = {"ts": MAX_SAFE_INT, "sig": "A" * 88}  # a pass at its longest, for the size check


@dataclass(frozen=True)
class Offer:
    """What a joiner learns from a code.

    Attributes:
        room: The room id (64 hex): the hash of the create entry's record.
        create: The signed create record, as JSON.
        code_entry: Hash of the host's `code_create` entry (64 hex).
        inviter_node: The host's iroh node id (64 hex).
        inviter_identity: The host's Ed25519 identity public key (64 hex).
    """

    room: str
    create: dict[str, Any]
    code_entry: str
    inviter_node: str
    inviter_identity: str

    def to_json(self) -> dict[str, Any]:
        """The offer's fields as they're sealed."""
        return {"v": VERSION, **self.__dict__}


@dataclass(frozen=True)
class JoinPass:
    """The host's pass for one joiner: `sig` over (room, code entry, joiner, node, `ts`)."""

    ts: int
    sig: str


@dataclass(frozen=True)
class Paired:
    """What a joiner gets from pairing: the verified offer and its join pass."""

    offer: Offer
    join_pass: JoinPass


def check_offer_size(offer: Offer) -> None:
    """Raise ValueError unless the offer's plaintext (with a pass) fits one pairing frame."""
    plain = {**offer.to_json(), "pass": WORST_CASE_PASS}
    if len(canonical_bytes(plain)) > MAX_OFFER_BYTES:
        raise ValueError(f"offer is over {MAX_OFFER_BYTES} bytes")


def seal(offer: Offer, join_pass: JoinPass, key: bytes) -> tuple[bytes, bytes]:
    """Encrypt `offer` and its pass under the session's seal key; returns (nonce, sealed)."""
    nonce = os.urandom(NONCE_BYTES)
    plain = canonical_bytes({**offer.to_json(), "pass": {"ts": join_pass.ts, "sig": join_pass.sig}})
    return nonce, AESGCM(key).encrypt(nonce, plain, AAD)


def verify_create(room: str, create: object) -> None:
    """The create must be a signed, valid `create` entry whose record hash is `room`."""
    record = verify_record(create, kind=LOG_KIND)
    body = validate_entry(record.body)
    if body["op"] != "create" or record.hash != room:
        raise PairingError("bad_payload", "the offer's room isn't its create entry")
    if "dm_with" in body:  # a direct message has its own card (dm/), never a code or invite
        raise PairingError("bad_payload", "a direct message can't be offered as a room")


def open_offer(nonce: bytes, sealed: bytes, key: bytes) -> Paired:
    """Decrypt and verify an offer and its pass.

    Raises:
        PairingError: reason "bad_payload" for any failure (decryption, shape, signature, hash).
    """
    try:
        plain = AESGCM(key).decrypt(nonce, sealed, AAD)
        fields = check_object(loads_strict(plain), _FIELDS, what="offer")
        verify_create(fields["room"], fields["create"])
    except PairingError:
        raise
    except (InvalidTag, JsonError, CheckError, RecordError, EntryError, ValueError) as error:
        raise PairingError("bad_payload", f"the host's offer is bad: {error}") from error
    offer = Offer(**{name: fields[name] for name in _FIELDS if name not in ("v", "pass")})
    return Paired(offer, JoinPass(**fields["pass"]))
