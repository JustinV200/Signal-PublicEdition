"""A synced content item: its signed body, how one is built and how a received one is checked.

Part of content/. Every chat line, agent entry, file version and so on is a signed record of kind
`room_item`, chained per author (spec 7.7 "Signed content"). The signed body is the envelope plus
`content`, the sha256 of the item's type fields. The fields travel beside the record in a
"bundle" and aren't signed directly, so the bare record (a stub) can be verified, stored and
forwarded without holding any content. This file checks the envelope, the content hash and the
size cap; each item type's owner unit validates its own fields.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signal_rooms.checks import (
    CheckError,
    any_object,
    check_object,
    hex_field,
    int_field,
    nullable,
    one_of,
)
from signal_rooms.signing import (
    MAX_RECORD_BYTES,
    RecordError,
    SignedRecord,
    canonical_bytes,
    sign_record,
    verify_record,
)

ITEM_KIND = "room_item"
ITEM_TYPES = ("chat", "agent", "file_version", "compact", "intent", "receipt_batch", "share")

_HASH = hex_field()
ENVELOPE = {
    "room": _HASH,  # the room id (the create entry's hash)
    "head": _HASH,  # the log head the author had when signing
    "aseq": int_field(1),  # the author's own sequence number, never repeated in a room
    "aprev": nullable(_HASH),  # hash of the author's previous item (None: a chain's first)
    "type": one_of(*ITEM_TYPES),
    "ts": int_field(0),  # unix seconds the author signed at
    "endpoint": hex_field(),  # the signing device's node id (it must be the bound one)
    "content": _HASH,  # sha256 of the canonical type fields
}


class ItemError(ValueError):
    """A content item that is malformed, badly signed or can't be built."""


@dataclass(frozen=True)
class ItemHeader:
    """The envelope fields of an item, apart from its type and content."""

    room: str
    head: str
    aseq: int
    aprev: str | None
    ts: int
    endpoint: str


def content_hash(fields: object) -> str:
    """sha256 (hex) of the canonical type fields.

    Raises:
        ItemError: the fields aren't an object, can't be signed, or are over the record cap.
    """
    if not isinstance(fields, dict):
        raise ItemError("item fields must be an object")
    try:
        data = canonical_bytes(fields)
    except RecordError as error:
        raise ItemError(f"item fields: {error}") from error
    if len(data) > MAX_RECORD_BYTES:
        raise ItemError(f"item fields are over {MAX_RECORD_BYTES} bytes")
    return hashlib.sha256(data).hexdigest()


def make_item_body(header: ItemHeader, item_type: str, fields: Mapping[str, Any]) -> dict:
    """Build a validated item body (envelope plus the content hash of `fields`).

    Raises:
        ItemError: the fields or the envelope are invalid.
    """
    body = {**vars(header), "type": item_type, "content": content_hash(dict(fields))}
    return validate_item(body)


def validate_item(body: object) -> dict:
    """Check an item body's envelope and return it.

    Raises:
        ItemError: the body isn't an object, or an envelope field is missing, bad or extra.
    """
    if (problem := any_object()(body)) is not None:
        raise ItemError(f"item body {problem}")
    assert isinstance(body, dict)
    try:
        return check_object(body, ENVELOPE, what="item")
    except CheckError as error:
        raise ItemError(str(error)) from error


def sign_item(
    key: Ed25519PrivateKey, header: ItemHeader, item_type: str, fields: Mapping[str, Any]
) -> SignedRecord:
    """Sign a new item with the author's identity key.

    Raises:
        ItemError: the body is invalid or the record is over the size cap.
    """
    body = make_item_body(header, item_type, fields)
    try:
        return sign_record(key, ITEM_KIND, body)
    except RecordError as error:
        raise ItemError(str(error)) from error


def verify_item(record: object) -> SignedRecord:
    """Check a received record's signature, kind and item envelope.

    Raises:
        ItemError: any failure, in words.
    """
    try:
        verified = verify_record(record, ITEM_KIND)
    except RecordError as error:
        raise ItemError(str(error)) from error
    validate_item(verified.body)
    return verified


def item_bundle(record: SignedRecord, fields: Mapping[str, Any] | None) -> dict:
    """The wire/disk form: the signed record, plus its type fields unless it's a stub."""
    bundle: dict[str, Any] = {"record": record.to_json()}
    if fields is not None:
        bundle["fields"] = dict(fields)
    return bundle


def open_bundle(bundle: object) -> tuple[SignedRecord, dict | None]:
    """Verify a bundle: the record, and its fields if present (they must match `content`).

    Raises:
        ItemError: wrong shape, a bad record, or fields that don't match the signed hash.
    """
    if (
        not isinstance(bundle, dict)
        or "record" not in bundle
        or not set(bundle) <= {"record", "fields"}
    ):
        raise ItemError("an item bundle is {record, fields?}")
    record = verify_item(bundle["record"])
    fields = bundle.get("fields")
    if fields is not None and content_hash(fields) != record.body["content"]:
        raise ItemError("fields don't match the signed content hash")
    return record, fields
