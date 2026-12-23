"""Stub signer and verifier that stand in for `signing`, so log tests need no keys.

The "signature" is a sha256 over author and body: enough to catch tampering. U07-U09 reuse it.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

KIND = "room_log"
FIELDS = {"kind", "author", "body", "sig"}


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _sig(author: str, body: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical({"author": author, "body": body})).hexdigest()


@dataclass(frozen=True)
class StubRecord:
    """A verified stub record."""

    hash: str
    author: str
    kind: str
    body: dict[str, Any]

    def to_json(self) -> dict[str, Any]:
        """The record as stored on disk."""
        return {
            "kind": self.kind,
            "author": self.author,
            "body": self.body,
            "sig": _sig(self.author, self.body),
        }


def stub_record(author: str, body: dict[str, Any], kind: str = KIND) -> dict[str, Any]:
    """Build a stub-signed record."""
    return {"kind": kind, "author": author, "body": body, "sig": _sig(author, body)}


def stub_verify(record: Any) -> StubRecord:
    """Check keys and the stub signature; raise ValueError like the real verifier."""
    if not isinstance(record, dict) or set(record) != FIELDS:
        raise ValueError("record has the wrong fields")
    if record["sig"] != _sig(record["author"], record["body"]):
        raise ValueError("bad signature")
    # Like signing.record_hash: what was signed, not the signature.
    unsigned = {name: value for name, value in record.items() if name != "sig"}
    record_hash = hashlib.sha256(_canonical(unsigned)).hexdigest()
    return StubRecord(record_hash, record["author"], record["kind"], record["body"])
