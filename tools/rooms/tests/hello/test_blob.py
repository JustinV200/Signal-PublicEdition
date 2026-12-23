"""The hello is the trust gate for a peer's bytes: every way to forge or replay one must fail."""

import base64
import json
from dataclasses import dataclass

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from signal_rooms.hello import (
    HELLO_SIG_CONTEXT,
    MAX_HELLO_BYTES,
    HelloError,
    build_hello,
    verify_hello,
)
from signal_rooms.identity import LoadedIdentity, Profile, create_identity, fingerprint

OTHER_NODE = "ab" * 32


def _public_hex(key: Ed25519PrivateKey) -> str:
    return key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


@dataclass
class Env:
    """A valid hello's parts, so a case can change one thing and re-sign."""

    identity: LoadedIdentity
    payload: dict
    blob: bytes

    def forge(self, mutate=None, key: Ed25519PrivateKey | None = None) -> bytes:
        """A blob for a changed copy of the payload, validly signed by `key` (default: ours)."""
        payload = json.loads(json.dumps(self.payload))
        if mutate:
            mutate(payload)
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        signature = (key or self.identity.identity_key).sign(HELLO_SIG_CONTEXT + raw)
        return json.dumps({"payload": _b64(raw), "sig": _b64(signature)}).encode()

    def outer(self, change) -> bytes:
        """The valid blob with its outer object changed."""
        outer = json.loads(self.blob)
        change(outer)
        return json.dumps(outer).encode()


@pytest.fixture
def env(state) -> Env:
    identity = create_identity(state)
    blob = build_hello(identity, Profile("Ann", "ANN-PC"))
    payload = json.loads(base64.b64decode(json.loads(blob)["payload"]))
    return Env(identity, payload, blob)


def _flip_sig(outer: dict) -> None:
    sig = bytearray(base64.b64decode(outer["sig"]))
    sig[0] ^= 1
    outer["sig"] = _b64(bytes(sig))


def _forged_by_another_key(env: Env) -> bytes:
    """A hello with a valid signature by a different key, which swapped in its own public key."""
    other = Ed25519PrivateKey.generate()
    return env.forge(lambda p: p["identity"].update(public_key=_public_hex(other)), other)


def _weak_identity(env: Env) -> bytes:
    """A hello nobody signed: under the identity point this fixed signature fits any payload."""
    point = bytes([1]) + bytes(31)
    outer = json.loads(
        env.forge(
            lambda p: (
                p["identity"].update(public_key=point.hex()),
                p["profile"].update(fingerprint=fingerprint(point)),
            )
        )
    )
    return json.dumps({**outer, "sig": _b64(point + bytes(32))}).encode()


# Each case builds a blob that must be refused; `node` is the node id the sidecar reports.
BAD_CASES = {
    "flipped signature byte": lambda e: (e.outer(_flip_sig), e.identity.endpoint_id),
    "replayed for another node": lambda e: (e.blob, OTHER_NODE),
    "domain changed": lambda e: (
        e.forge(lambda p: p.update(domain="other/domain")),
        e.identity.endpoint_id,
    ),
    "hello v2": lambda e: (e.forge(lambda p: p.update(v=2)), e.identity.endpoint_id),
    "hello v true": lambda e: (e.forge(lambda p: p.update(v=True)), e.identity.endpoint_id),
    "identity alg ed448": lambda e: (
        e.forge(lambda p: p["identity"].update(alg="ed448")),
        e.identity.endpoint_id,
    ),
    "identity v2": lambda e: (
        e.forge(lambda p: p["identity"].update(v=2)),
        e.identity.endpoint_id,
    ),
    "too large": lambda e: (b"x" * (MAX_HELLO_BYTES + 1), e.identity.endpoint_id),
    "outer not json": lambda e: (b"not json", e.identity.endpoint_id),
    "outer extra key": lambda e: (e.outer(lambda o: o.update(extra="x")), e.identity.endpoint_id),
    "sig not base64": lambda e: (e.outer(lambda o: o.update(sig="!!")), e.identity.endpoint_id),
    "payload missing profile": lambda e: (
        e.forge(lambda p: p.pop("profile")),
        e.identity.endpoint_id,
    ),
    "payload extra key": lambda e: (
        e.forge(lambda p: p.update(extra=1)),
        e.identity.endpoint_id,
    ),
    "valid signature by another key": lambda e: (
        _forged_by_another_key(e),
        e.identity.endpoint_id,
    ),
    "weak identity key": lambda e: (_weak_identity(e), e.identity.endpoint_id),
    "fingerprint of another key": lambda e: (
        e.forge(lambda p: p["profile"].update(fingerprint=fingerprint(b"\x07" * 32))),
        e.identity.endpoint_id,
    ),
    "display name with bidi override": lambda e: (
        e.forge(lambda p: p["profile"].update(display_name="Ann‮")),
        e.identity.endpoint_id,
    ),
}


def test_valid_hello_round_trips_to_a_peer_profile(env):
    peer = verify_hello(env.blob, env.identity.endpoint_id.upper())
    assert peer.node_id == env.identity.endpoint_id
    assert peer.identity_public_key == env.identity.identity_public_key
    assert (peer.display_name, peer.machine_name) == ("Ann", "ANN-PC")
    assert peer.fingerprint == fingerprint(bytes.fromhex(peer.identity_public_key))


@pytest.mark.parametrize("case", BAD_CASES)
def test_forged_or_replayed_hello_is_refused(env, case):
    blob, node = BAD_CASES[case](env)
    with pytest.raises(HelloError):
        verify_hello(blob, node)
