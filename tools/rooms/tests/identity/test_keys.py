"""identity.json: both keys sealed, never plaintext, never replaced, and a bad record refused."""

import base64
import json
import re

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from signal_rooms.identity import IdentityError, create_identity, fingerprint, load_identity
from signal_rooms.identity.keys import IDENTITY_FILE


def test_create_writes_sealed_distinct_keys_and_refuses_a_second(state):
    identity = create_identity(state)
    text = (state / IDENTITY_FILE).read_text(encoding="utf-8")
    data = json.loads(text)
    for name in ("identity", "endpoint"):
        assert data[name]["alg"] == "ed25519" and data[name]["v"] == 1
    assert data["identity"]["public_key"] != data["endpoint"]["public_key"]
    assert identity.endpoint_id == data["endpoint"]["public_key"]
    seed = identity.endpoint_seed()
    assert seed.hex() not in text and base64.b64encode(seed).decode() not in text
    with pytest.raises(IdentityError):
        create_identity(state)


def test_load_round_trip_matches_the_endpoint_seed(state):
    created = create_identity(state)
    loaded = load_identity(state)
    assert (loaded.identity_public_key, loaded.endpoint_id) == (
        created.identity_public_key,
        created.endpoint_id,
    )
    public = Ed25519PrivateKey.from_private_bytes(loaded.endpoint_seed()).public_key()
    assert public.public_bytes(Encoding.Raw, PublicFormat.Raw).hex() == loaded.endpoint_id


@pytest.mark.parametrize(("field", "value"), [("alg", "ed448"), ("v", 2)])
def test_unknown_alg_or_version_is_refused(state, field, value):
    create_identity(state)
    path = state / IDENTITY_FILE
    data = json.loads(path.read_text(encoding="utf-8"))
    data["identity"][field] = value
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(IdentityError):
        load_identity(state)


def test_fingerprint_shape_and_uniqueness():
    first, second = fingerprint(b"\x01" * 32), fingerprint(b"\x02" * 32)
    assert re.fullmatch(r"([A-Z2-7]{4}-){7}[A-Z2-7]{4}", first)
    assert first != second
