"""Pairing key derivation: the rendezvous key, the PAKE password and ids, the session keys.

Part of pairing/. Everything is HKDF-SHA256 or sha256. Only the public part of a code feeds the
rendezvous key, so a recording of the rendezvous never lets anyone test the secret offline.
"""

import hashlib
from dataclasses import dataclass, field

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from signal_rooms.pairing.code import JoinCode

KEY_BYTES = 32
RENDEZVOUS_INFO = b"signal-rooms rendezvous v1"
PASSWORD_PREFIX = b"signal-rooms code v1\x00"
ID_JOINER = b"signal-rooms joiner v1"
ID_INVITER = b"signal-rooms inviter v1"
_SESSION_INFO = b"signal-rooms pair v1 "


@dataclass(frozen=True)
class SessionKeys:
    """Three independent 32-byte keys from one PAKE run: two confirm tags and the seal key."""

    confirm_inviter: bytes = field(repr=False)
    confirm_joiner: bytes = field(repr=False)
    seal: bytes = field(repr=False)


def _hkdf(secret: bytes, salt: bytes | None, info: bytes) -> bytes:
    return HKDF(hashes.SHA256(), KEY_BYTES, salt, info).derive(secret)


def rendezvous_key(public: str) -> bytes:
    """The Ed25519 seed of the rendezvous endpoint for a code's public part."""
    return _hkdf(public.encode("ascii"), None, RENDEZVOUS_INFO)


def rendezvous_node_id(key: bytes) -> str:
    """The node id (Ed25519 public key, lowercase hex) a rendezvous key gives."""
    public = Ed25519PrivateKey.from_private_bytes(key).public_key()
    return public.public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def public_hash(public: str) -> str:
    """sha256 hex of the public part: what a `code_create` entry's `code` field holds."""
    return hashlib.sha256(public.encode("ascii")).hexdigest()


def spake_password(code: JoinCode) -> bytes:
    """The PAKE password: the whole canonical code under a domain prefix."""
    return PASSWORD_PREFIX + code.text.encode("ascii")


def session_keys(shared: bytes, rendezvous_id: str, joiner_node: str, sid: str) -> SessionKeys:
    """Split the PAKE key into confirm and seal keys, bound to this session.

    Binding the joiner's link-authenticated node id stops a relayed session: a middleman
    forwarding between two honest parties gets keys for the wrong node id.
    """
    salt = hashlib.sha256(f"{rendezvous_id}|{joiner_node}|{sid}".encode()).digest()
    return SessionKeys(
        _hkdf(shared, salt, _SESSION_INFO + b"confirm inviter"),
        _hkdf(shared, salt, _SESSION_INFO + b"confirm joiner"),
        _hkdf(shared, salt, _SESSION_INFO + b"seal"),
    )
