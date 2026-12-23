"""The signed record shape and how one is made.

Part of signing/. verify.py checks records; this file builds them. Who may call sign_record is
the daemon's console-token rule, not this module's.
"""

import base64
import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from signal_rooms.signing.canonical import RecordError, canonical_bytes

RECORD_ALG = "ed25519"
RECORD_VERSION = 1
# Canonical bytes of the whole record incl. sig; file versions carry metadata only.
MAX_RECORD_BYTES = 64 * 1024
KIND_PATTERN = r"[a-z][a-z0-9_]{0,31}"
SIGNATURE_BYTES = 64
RECORD_FIELDS = frozenset({"alg", "v", "kind", "author", "body", "sig"})


@dataclass(frozen=True)
class SignedRecord:
    """A verified record: the six wire fields plus its hash."""

    alg: str
    v: int
    kind: str
    author: str
    body: dict[str, Any]
    sig: str
    hash: str

    def to_json(self) -> dict[str, Any]:
        """The six wire fields (no hash), ready to send or store."""
        return {
            "alg": self.alg,
            "v": self.v,
            "kind": self.kind,
            "author": self.author,
            "body": self.body,
            "sig": self.sig,
        }


def signing_bytes(kind: str, body: Mapping[str, Any]) -> bytes:
    """What gets signed: a per-kind domain line plus the canonical body (no cross-kind replay)."""
    domain = f"signal-rooms {kind} v{RECORD_VERSION}\x00".encode("ascii")
    return domain + canonical_bytes(body)


def record_hash(record_json: Mapping[str, Any]) -> str:
    """sha256 (lowercase hex) of the canonical record without its `sig`.

    A record's identity is what was signed. Ed25519 lets a key sign one body in many valid ways,
    so with `sig` in the hash whoever holds a key could repeat a one-time act as a new record.
    Callers hash only records they made or verified: the hash says nothing about the signature.
    """
    unsigned = {name: value for name, value in record_json.items() if name != "sig"}
    return hashlib.sha256(canonical_bytes(unsigned)).hexdigest()


def sign_record(key: Ed25519PrivateKey, kind: str, body: Mapping[str, Any]) -> SignedRecord:
    """Sign `body` as a record of `kind` with `key`; the author is the key's public key.

    Raises:
        RecordError: bad kind, body not a dict, unsignable values, or record over the size cap.
    """
    if not isinstance(kind, str) or not re.fullmatch(KIND_PATTERN, kind):
        raise RecordError("record kind must be lowercase letters, digits and underscores")
    if not isinstance(body, dict):
        raise RecordError("record body must be an object")
    author = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    body = json.loads(canonical_bytes(body))  # private copy: later caller edits can't stale .hash
    wire = {
        "alg": RECORD_ALG,
        "v": RECORD_VERSION,
        "kind": kind,
        "author": author,
        "body": body,
        "sig": base64.b64encode(bytes(SIGNATURE_BYTES)).decode(),  # placeholder, same length
    }
    # Size is refused before any signature work.
    if len(canonical_bytes(wire)) > MAX_RECORD_BYTES:
        raise RecordError(f"record is over {MAX_RECORD_BYTES} bytes")
    wire["sig"] = base64.b64encode(key.sign(signing_bytes(kind, body))).decode()
    return SignedRecord(**wire, hash=record_hash(wire))
