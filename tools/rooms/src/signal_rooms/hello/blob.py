"""The signed hello: what two installs swap when they first meet (contract 3.5).

`build_hello` signs a payload with the identity key; `verify_hello` is the only gate a peer's
bytes pass through. The sidecar treats the blob as opaque, so every check is here: size, exact
shape, domain, versions, signature, that the hello is for the node that sent it (stops replays)
and that the fingerprint belongs to the key. The signature covers the transmitted payload bytes,
so nothing is re-canonicalised on the verifying side.
"""

import base64
import binascii
import json
from dataclasses import dataclass
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from signal_rooms.checks import public_key_problem
from signal_rooms.identity import LoadedIdentity, Profile, ProfileError, fingerprint, wire_profile
from signal_rooms.identity.keys import KEY_ALG, KEY_VERSION
from signal_rooms.identity.profile import PROFILE_VERSION, validate_name

MAX_HELLO_BYTES = 16384
HELLO_DOMAIN = "signal/rooms/hello"
HELLO_VERSION = 1
HELLO_SIG_CONTEXT = b"signal-rooms hello v1\x00"
SIGNATURE_BYTES = 64
KEY_HEX_CHARS = 64
HEX_DIGITS = frozenset("0123456789abcdef")


class HelloError(ValueError):
    """A hello failed a check; the message says which, in words."""


@dataclass(frozen=True)
class PeerProfile:
    """A verified peer: who they are, as proven by their hello."""

    node_id: str
    identity_alg: str
    identity_v: int
    identity_public_key: str
    fingerprint: str
    display_name: str
    machine_name: str

    def to_json(self) -> dict:
        """The `peer` shape of the daemon's /hello and /peers replies."""
        return {
            "node_id": self.node_id,
            "fingerprint": self.fingerprint,
            "display_name": self.display_name,
            "machine_name": self.machine_name,
            "identity_key": {
                "alg": self.identity_alg,
                "v": self.identity_v,
                "public_key": self.identity_public_key,
            },
        }


def build_hello(identity: LoadedIdentity, profile: Profile) -> bytes:
    """Sign this install's hello. The result is at most MAX_HELLO_BYTES (names are capped)."""
    payload = {
        "domain": HELLO_DOMAIN,
        "v": HELLO_VERSION,
        "identity": {"alg": KEY_ALG, "v": KEY_VERSION, "public_key": identity.identity_public_key},
        "endpoint_id": identity.endpoint_id,
        "profile": wire_profile(profile, identity.identity_public_key),
    }
    payload_bytes = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    signature = identity.identity_key.sign(HELLO_SIG_CONTEXT + payload_bytes)
    outer = {
        "payload": base64.b64encode(payload_bytes).decode("ascii"),
        "sig": base64.b64encode(signature).decode("ascii"),
    }
    return json.dumps(outer, separators=(",", ":")).encode("utf-8")


def verify_hello(blob: bytes, remote_node_id: str) -> PeerProfile:
    """Check a peer's hello in the contract's order and return who it proves them to be.

    Args:
        blob: The hello bytes the peer sent.
        remote_node_id: The TLS-authenticated node id the sidecar reports for that peer.

    Raises:
        HelloError: Any check failed; the message says which.
    """
    if len(blob) > MAX_HELLO_BYTES:
        raise HelloError("hello is too large")
    outer = _json_object(blob, {"payload", "sig"}, "hello")
    payload_bytes = _b64(outer["payload"], "payload")
    signature = _b64(outer["sig"], "sig")
    if len(signature) != SIGNATURE_BYTES:
        raise HelloError("signature is the wrong size")
    payload = _json_object(
        payload_bytes, {"domain", "v", "identity", "endpoint_id", "profile"}, "payload"
    )
    if payload["domain"] != HELLO_DOMAIN or not _is_version(payload["v"], HELLO_VERSION):
        raise HelloError("unsupported hello version")
    identity_key = _identity_key(payload["identity"])
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(identity_key)).verify(
            signature, HELLO_SIG_CONTEXT + payload_bytes
        )
    except InvalidSignature:
        raise HelloError("bad signature") from None
    if payload["endpoint_id"] != remote_node_id.lower():
        raise HelloError("hello is for another node")
    _refuse_weak(payload["endpoint_id"], "node id")
    return _peer(payload, identity_key, remote_node_id.lower())


def _is_version(value: Any, expected: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value == expected


def _json_object(raw: bytes, keys: set[str], what: str) -> dict[str, Any]:
    """Parse `raw` as a JSON object with exactly `keys`."""
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise HelloError(f"{what} isn't JSON") from None
    if not isinstance(data, dict) or set(data) != keys:
        raise HelloError(f"{what} has the wrong fields")
    return data


def _b64(text: Any, what: str) -> bytes:
    if not isinstance(text, str):
        raise HelloError(f"{what} must be text")
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise HelloError(f"{what} isn't base64") from None


def _identity_key(identity: Any) -> str:
    """The identity public key hex, after the alg, version and shape checks."""
    if not isinstance(identity, dict) or set(identity) != {"alg", "v", "public_key"}:
        raise HelloError("identity has the wrong fields")
    if identity["alg"] != KEY_ALG or not _is_version(identity["v"], KEY_VERSION):
        raise HelloError("unsupported identity key alg/version")
    key = identity["public_key"]
    if not isinstance(key, str) or len(key) != KEY_HEX_CHARS or not set(key) <= HEX_DIGITS:
        raise HelloError("identity public key isn't 64 lowercase hex characters")
    _refuse_weak(key, "identity public key")
    return key


def _refuse_weak(key: str, what: str) -> None:
    """Raise HelloError unless the hex `key` is a usable Ed25519 public key."""
    problem = public_key_problem(bytes.fromhex(key))
    if problem:
        raise HelloError(f"{what} {problem}")


def _peer(payload: dict[str, Any], identity_key: str, node_id: str) -> PeerProfile:
    profile = payload["profile"]
    fields = {"v", "display_name", "machine_name", "fingerprint"}
    if not isinstance(profile, dict) or set(profile) != fields:
        raise HelloError("profile has the wrong fields")
    try:
        if not _is_version(profile["v"], PROFILE_VERSION):
            raise HelloError("unsupported profile version")
        display_name = validate_name(profile["display_name"], "display_name")
        machine_name = validate_name(profile["machine_name"], "machine_name")
    except ProfileError as error:
        raise HelloError(str(error)) from None
    if profile["fingerprint"] != fingerprint(bytes.fromhex(identity_key)):
        raise HelloError("fingerprint doesn't match key")
    return PeerProfile(
        node_id,
        KEY_ALG,
        KEY_VERSION,
        identity_key,
        profile["fingerprint"],
        display_name,
        machine_name,
    )
