"""The two Ed25519 keys of an install, sealed on disk in identity.json.

The identity key signs hellos (and, from M4, room logs); the endpoint key is the iroh node id's
secret and goes to the sidecar. They're generated separately, and each seed is only ever on
disk as a `protect()` blob (DPAPI or keyring AES-GCM) with its own entropy, so swapping the
blobs fails. Only the daemon loads the identity key at runtime; `identity init` makes it once.
"""

import base64
import binascii
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from signal_rooms.owner_only import write_json_atomic
from signal_rooms.secrets import protect, unprotect

KEY_ALG = "ed25519"
KEY_VERSION = 1
IDENTITY_FILE = "identity.json"
# A move to another PC (moving.py): the identity on its way here, and the one that has left.
ARRIVING_FILE = "identity.arriving.json"
MOVED_FILE = "identity.moved.json"
FILE_VERSION = 1
IDENTITY_ENTROPY = b"signal-rooms identity-key v1"
ENDPOINT_ENTROPY = b"signal-rooms endpoint-key v1"
SEED_BYTES = 32
RECORD_FIELDS = ("alg", "v", "public_key", "secret_blob", "created")


class IdentityError(Exception):
    """identity.json is missing, already there, malformed, of an unknown kind or doesn't match."""


@dataclass(frozen=True)
class KeyRecord:
    """One key as stored: its public half and its sealed seed."""

    alg: str
    v: int
    public_key: str
    secret_blob: str
    created: str


@dataclass(frozen=True)
class LoadedIdentity:
    """A loaded install identity. The endpoint seed is decrypted only when asked for."""

    identity_key: Ed25519PrivateKey
    identity_public_key: str
    endpoint_id: str
    state_dir: Path

    def endpoint_seed(self) -> bytes:
        """The iroh endpoint's 32-byte secret, decrypted now (for the sidecar start only).

        Raises:
            IdentityError: identity.json is unreadable or the key doesn't match its node id.
            SecretStoreError: The secret store couldn't decrypt it.
        """
        seed = _open_seed(_read_records(self.state_dir)[1], ENDPOINT_ENTROPY)
        if _public_hex(Ed25519PrivateKey.from_private_bytes(seed)) != self.endpoint_id:
            raise IdentityError("The endpoint key doesn't match its node id.")
        return seed


def has_identity(state_dir: Path) -> bool:
    """Whether identity.json exists in `state_dir`."""
    return (state_dir / IDENTITY_FILE).is_file()


def moving_words(state_dir: Path) -> str | None:
    """Why no identity may be made here, when one is arriving or has moved away; else None."""
    if not any((state_dir / name).exists() for name in (ARRIVING_FILE, MOVED_FILE)):
        return None
    return "an identity is arriving here or has moved to another PC; see `fleet status`."


def public_keys(state_dir: Path) -> tuple[str, str]:
    """(identity public key hex, endpoint id) read from identity.json without decrypting anything.

    Raises:
        IdentityError: Missing, malformed or of an unknown alg or version.
    """
    identity_record, endpoint_record = _read_records(state_dir)
    return identity_record.public_key, endpoint_record.public_key


def create_identity(state_dir: Path) -> LoadedIdentity:
    """Generate both keys, seal them and write identity.json.

    Raises:
        IdentityError: An identity already exists (this never overwrites keys).
        SecretStoreError: The secret store couldn't seal a seed.
    """
    if has_identity(state_dir):
        raise IdentityError(f"{state_dir / IDENTITY_FILE} already exists; keys are never replaced.")
    data = {
        "v": FILE_VERSION,
        "identity": asdict(_new_record(IDENTITY_ENTROPY)),
        "endpoint": asdict(_new_record(ENDPOINT_ENTROPY)),
    }
    write_json_atomic(state_dir / IDENTITY_FILE, data)
    return load_identity(state_dir)


def load_identity(state_dir: Path) -> LoadedIdentity:
    """Read identity.json and decrypt the identity key.

    Raises:
        IdentityError: Missing, malformed, an unknown alg or version, or a key that doesn't
            match its stored public key.
        SecretStoreError: The secret store couldn't decrypt (wrong user, tampered blob).
    """
    identity_record, endpoint_record = _read_records(state_dir)
    key = Ed25519PrivateKey.from_private_bytes(_open_seed(identity_record, IDENTITY_ENTROPY))
    if _public_hex(key) != identity_record.public_key:
        raise IdentityError("The identity key doesn't match its stored public key.")
    # The endpoint seed stays sealed, but its blob must still open and match its node id.
    endpoint_seed = _open_seed(endpoint_record, ENDPOINT_ENTROPY)
    if (
        _public_hex(Ed25519PrivateKey.from_private_bytes(endpoint_seed))
        != endpoint_record.public_key
    ):
        raise IdentityError("The endpoint key doesn't match its stored public key.")
    return LoadedIdentity(key, identity_record.public_key, endpoint_record.public_key, state_dir)


def _new_record(entropy: bytes) -> KeyRecord:
    key = Ed25519PrivateKey.generate()
    seed = key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    blob = base64.b64encode(protect(seed, entropy)).decode("ascii")
    created = datetime.now(UTC).isoformat(timespec="seconds")
    return KeyRecord(KEY_ALG, KEY_VERSION, _public_hex(key), blob, created)


def _public_hex(key: Ed25519PrivateKey) -> str:
    return key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def _open_seed(record: KeyRecord, entropy: bytes) -> bytes:
    try:
        blob = base64.b64decode(record.secret_blob, validate=True)
    except (binascii.Error, ValueError):
        raise IdentityError("identity.json holds a corrupt key blob.") from None
    seed = unprotect(blob, entropy)  # SecretStoreError passes through
    if len(seed) != SEED_BYTES:
        raise IdentityError("identity.json holds a key of the wrong size.")
    return seed


def _read_records(state_dir: Path) -> tuple[KeyRecord, KeyRecord]:
    path = state_dir / IDENTITY_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        advice = moving_words(state_dir) or "run `rooms identity init`."
        raise IdentityError(f"No identity here ({path} is missing); {advice}") from None
    except (OSError, ValueError) as error:
        raise IdentityError(f"Can't read {path}: {error}") from None
    if not isinstance(data, dict) or data.get("v") != FILE_VERSION:
        raise IdentityError(f"{path} isn't a version {FILE_VERSION} identity file.")
    return _record(data.get("identity"), "identity"), _record(data.get("endpoint"), "endpoint")


def _record(raw: Any, name: str) -> KeyRecord:
    if not isinstance(raw, dict) or set(raw) != set(RECORD_FIELDS):
        raise IdentityError(f"The {name} key record is malformed.")
    if raw["alg"] != KEY_ALG or raw["v"] != KEY_VERSION or isinstance(raw["v"], bool):
        raise IdentityError(f"The {name} key uses an unsupported alg or version.")
    if not all(isinstance(raw[field], str) for field in RECORD_FIELDS if field != "v"):
        raise IdentityError(f"The {name} key record is malformed.")
    return KeyRecord(**raw)
