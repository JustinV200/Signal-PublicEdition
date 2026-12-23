"""fingerprint: the short human-checkable name of a public key ("Signal fingerprint v1").

SHA-256 over a domain tag and the key, first 20 bytes, base32, in 8 groups of 4. Two people
compare it out loud to be sure a key is the one they meant.
"""

import base64
import hashlib

PUBLIC_KEY_BYTES = 32
FINGERPRINT_TAG = b"signal-fingerprint\x00ed25519\x00v1\x00"
DIGEST_BYTES = 20  # 160 bits -> exactly 32 base32 characters, no padding
GROUP_CHARS = 4


def fingerprint(public_key: bytes) -> str:
    """The fingerprint of an Ed25519 public key, like `K7Q4-MZ2A-...` (39 characters).

    Raises:
        ValueError: `public_key` isn't 32 bytes.
    """
    if len(public_key) != PUBLIC_KEY_BYTES:
        raise ValueError("an Ed25519 public key is 32 bytes")
    digest = hashlib.sha256(FINGERPRINT_TAG + public_key).digest()[:DIGEST_BYTES]
    text = base64.b32encode(digest).decode("ascii")
    return "-".join(text[i : i + GROUP_CHARS] for i in range(0, len(text), GROUP_CHARS))
