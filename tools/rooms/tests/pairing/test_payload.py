"""The sealed offer: an honest one opens; every kind of tampering is `bad_payload`."""

import copy

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from signal_rooms.log import EntryHeader
from signal_rooms.pairing import JoinPass, Offer, Paired, PairingError
from signal_rooms.pairing.payload import AAD, open_offer, seal
from signal_rooms.signing import canonical_bytes

KEY = b"\x01" * 32
PASS = JoinPass(1_000_000, "A" * 86 + "==")


def _sealed_by_hand(fields: dict) -> tuple[bytes, bytes]:
    """Seal arbitrary plaintext fields the way `seal` does, to forge shapes `seal` won't."""
    nonce = b"\x02" * 12
    return nonce, AESGCM(KEY).encrypt(nonce, canonical_bytes(fields), AAD)


def _with(offer: Offer, **changes) -> Offer:
    return Offer(**{**offer.__dict__, **changes})


def test_honest_offer_opens(world) -> None:
    assert open_offer(*seal(world.offer, PASS, KEY), KEY) == Paired(world.offer, PASS)


@pytest.mark.parametrize(
    "case",
    [
        "flipped_byte",
        "wrong_key",
        "edited_create",
        "room_not_hash",
        "not_a_create",
        "extra_field",
        "pass_missing",
    ],
)
def test_offer_tamper_table(world, case: str) -> None:
    offer, key = world.offer, KEY
    if case == "edited_create":
        create = copy.deepcopy(offer.create)
        create["body"]["name"] = "Hacked"
        offer = _with(offer, create=create)
    elif case == "room_not_hash":
        offer = _with(offer, room="00" * 32)
    elif case == "not_a_create":
        # A genuinely signed entry whose hash is the room id, but it isn't a create.
        clear = world.signed("clear", EntryHeader(world.record.hash, world.record.hash, 2, 5), {})
        offer = _with(offer, room=clear.hash, create=clear.to_json())
    nonce, sealed = seal(offer, PASS, key)
    if case == "flipped_byte":
        sealed = bytes([sealed[0] ^ 1]) + sealed[1:]
    elif case == "wrong_key":
        key = b"\x09" * 32
    elif case == "extra_field":
        nonce, sealed = _sealed_by_hand({**offer.to_json(), "pass": PASS.__dict__, "extra": 1})
    elif case == "pass_missing":
        nonce, sealed = _sealed_by_hand(offer.to_json())
    with pytest.raises(PairingError) as refused:
        open_offer(nonce, sealed, key)
    assert refused.value.reason == "bad_payload"
