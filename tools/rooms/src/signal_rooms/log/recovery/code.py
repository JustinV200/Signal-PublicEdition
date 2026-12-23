"""The owner's recovery code and the Ed25519 key derived from it.

Part of log/recovery. A code is made when a room is created (and for each new recovery key); it
is kept only sealed on its PC until saved (membership/recovery_file.py). The log holds only the
public half.
"""

import base64
import re
import secrets
from dataclasses import dataclass, field

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

CODE_BYTES = 15  # 120 bits of entropy
GROUP_CHARS = 4  # characters per dash-separated group when shown
KDF_INFO = b"signal-rooms recovery-key v1"
RECOVERY_ALG = "ed25519"
RECOVERY_VERSION = 1
_CODE_CHARS = CODE_BYTES * 8 // 5  # base32 carries 5 bits a character: 24
_BASE32 = re.compile(r"[A-Z2-7]+")
# Characters base32 lacks, read as their lookalikes.
_LOOKALIKES = str.maketrans({"0": "O", "1": "I", "8": "B"})


class RecoveryCodeError(ValueError):
    """The typed text isn't a recovery code."""


@dataclass(frozen=True)
class NewRecovery:
    """A fresh code (never stored in the clear) and the commit that goes in the log."""

    code: str = field(repr=False)
    commit: dict


def parse_recovery_code(text: str) -> bytes:
    """The 15 secret bytes of a typed code (any case, spaces, dashes, 0/1/8 lookalikes).

    Raises:
        RecoveryCodeError: not exactly 24 base32 characters after cleaning.
    """
    cleaned = re.sub(r"[\s-]", "", text).upper().translate(_LOOKALIKES)
    if len(cleaned) != _CODE_CHARS or not _BASE32.fullmatch(cleaned):
        raise RecoveryCodeError("a recovery code is 24 letters and digits")
    return base64.b32decode(cleaned)


def derive_recovery_key(text: str) -> Ed25519PrivateKey:
    """The recovery signing key for a typed code. Raises RecoveryCodeError on a bad code."""
    secret = parse_recovery_code(text)
    seed = HKDF(hashes.SHA256(), 32, None, KDF_INFO).derive(secret)
    return Ed25519PrivateKey.from_private_bytes(seed)


def recovery_commit(key: Ed25519PrivateKey) -> dict:
    """The `recovery_key` log field (the public half) for `key`."""
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    return {"alg": RECOVERY_ALG, "v": RECOVERY_VERSION, "public_key": public}


def new_recovery() -> NewRecovery:
    """A new random code and its commit."""
    text = base64.b32encode(secrets.token_bytes(CODE_BYTES)).decode()
    code = "-".join(text[i : i + GROUP_CHARS] for i in range(0, len(text), GROUP_CHARS))
    return NewRecovery(code, recovery_commit(derive_recovery_key(code)))
