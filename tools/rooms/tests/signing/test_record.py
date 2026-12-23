"""Tests for signed records: round trip, pinned hash, tamper and replay refusals."""

import base64
import copy
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signal_rooms.signing import RecordError, sign_record, verify_record

KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
OTHER = Ed25519PrivateKey.from_private_bytes(bytes(range(1, 33)))
BODY = {"b": [1, "x", None, True], "a": "é"}
# Pinned so a change to canonical bytes (which would fork every room log) fails loudly.
PINNED_HASH = "f01ee69869f5894698e77586b31e1de50736c655c7b4f09e972cf08c877dfcd2"


def _wire(kind: str = "room_log", key: Ed25519PrivateKey = KEY) -> dict:
    return sign_record(key, kind, BODY).to_json()


def test_sign_verify_round_trip_and_pinned_hash():
    record = sign_record(KEY, "room_log", BODY)
    verified = verify_record(record.to_json(), "room_log")
    assert verified.hash == record.hash == PINNED_HASH
    again = json.loads(json.dumps(record.to_json(), indent=3))
    assert verify_record(again, "room_log").hash == record.hash
    assert (verified.kind, verified.body) == ("room_log", BODY)


def _mutate(change):
    record = _wire()
    change(record)
    return record


def _flip_sig(r):
    sig = bytearray(base64.b64decode(r["sig"]))
    sig[0] ^= 1
    r["sig"] = base64.b64encode(bytes(sig)).decode()


def _cross_kind(r):
    # Signed as a room_item, then relabelled: only the signature domain can catch this.
    r.update(_wire("room_item"), kind="room_log")


TAMPERED = {
    "flipped sig byte": (_mutate(_flip_sig), "bad signature"),
    "body changed": (_mutate(lambda r: r["body"].update(a="z")), "bad signature"),
    "author swapped": (_mutate(lambda r: r.update(author=_wire(key=OTHER)["author"])), "bad sig"),
    "extra key": (_mutate(lambda r: r.update(extra=1)), "wrong fields"),
    "missing sig": (_mutate(lambda r: r.pop("sig")), "wrong fields"),
    "alg ed448": (_mutate(lambda r: r.update(alg="ed448")), "alg/version"),
    "v 2": (_mutate(lambda r: r.update(v=2)), "alg/version"),
    "v true": (_mutate(lambda r: r.update(v=True)), "alg/version"),
    "kind changed, signed as room_item": (_mutate(_cross_kind), "bad signature"),
    "uppercase author": (_mutate(lambda r: r.update(author=r["author"].upper())), "author"),
    "sig no padding": (_mutate(lambda r: r.update(sig=r["sig"].rstrip("="))), "sig"),
    "sig 63 bytes": (_mutate(lambda r: r.update(sig=base64.b64encode(bytes(63)).decode())), "sig"),
    "float in body": (_mutate(lambda r: r["body"].update(f=1.5)), "float"),
    "oversize body": (_mutate(lambda r: r["body"].update(big="x" * 70000)), "over"),
    "valid room_item as room_log": (_wire("room_item"), "expected room_log"),
    "not a dict": ([1], "wrong fields"),
}


@pytest.mark.parametrize(("record", "match"), TAMPERED.values(), ids=TAMPERED.keys())
def test_tampered_or_foreign_records_are_refused(record, match):
    with pytest.raises(RecordError, match=match):
        verify_record(copy.deepcopy(record), "room_log")


@pytest.mark.parametrize(
    ("kind", "body"),
    [("Room", {}), ("", {}), ("room_log", {"big": "x" * 70000}), ("room_log", {"f": 1.5})],
)
def test_sign_refuses_bad_kind_and_oversize(kind, body):
    with pytest.raises(RecordError):
        sign_record(KEY, kind, body)


def test_record_body_is_a_private_copy():
    body = {"a": 1}
    record = sign_record(KEY, "room_log", body)
    body["a"] = 2
    assert record.body == {"a": 1}
