"""Tests for signed content items: the round trip and what is refused."""

import copy

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signal_rooms.content import (
    ItemError,
    ItemHeader,
    item_bundle,
    make_item_body,
    open_bundle,
    sign_item,
    verify_item,
)
from signal_rooms.signing import sign_record

H1, H2, NODE = "a1" * 32, "b2" * 32, "e5" * 32
HEADER = ItemHeader(H1, H2, 1, None, 1_800_000_000, NODE)


def test_round_trip():
    signed = sign_item(Ed25519PrivateKey.generate(), HEADER, "chat", {"text": "hello"})
    verified = verify_item(signed.to_json())
    assert verified.body == signed.body and verified.hash == signed.hash


def _tampered():
    wire = sign_item(Ed25519PrivateKey.generate(), HEADER, "chat", {"text": "x"}).to_json()
    wire["body"]["text"] = "y"
    return wire


def _with(**changes):
    body = make_item_body(HEADER, "chat", {"text": "x"}) | changes
    return sign_record(Ed25519PrivateKey.generate(), "room_item", body).to_json()


@pytest.mark.parametrize(
    "record",
    [
        sign_record(Ed25519PrivateKey.generate(), "room_log", {"op": "kick"}).to_json(),
        _with(type="bogus"),
        _with(aseq=0),
        _with(endpoint="zz"),
        _tampered(),
    ],
    ids=["log kind", "unknown type", "aseq 0", "bad endpoint", "tampered body"],
)
def test_refused(record):
    with pytest.raises(ItemError):
        verify_item(copy.deepcopy(record))


def test_fields_must_match_the_signed_content_hash_but_a_stub_needs_none():
    signed = sign_item(Ed25519PrivateKey.generate(), HEADER, "chat", {"text": "hello"})
    assert open_bundle(item_bundle(signed, None))[1] is None  # a stub verifies on its own
    assert open_bundle(item_bundle(signed, {"text": "hello"}))[1] == {"text": "hello"}
    with pytest.raises(ItemError, match="content hash"):
        open_bundle(item_bundle(signed, {"text": "changed"}))
