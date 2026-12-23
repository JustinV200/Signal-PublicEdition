"""The Linux seal: AES-256-GCM under the key file (linux_key).

Blob: a version byte, a 12-byte nonce, then the ciphertext. The version byte and
the entropy are authenticated, so a blob made for another use won't open.

No keyring, on purpose: the profile beside the cookie file holds the same
sign-ins under Chromium's public key, so a keyring would add a way to hang and no
protection.
"""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from browser_tool.cookie_store import linux_key
from browser_tool.cookie_store.errors import SealError

VERSION = b"\x01"
NONCE_BYTES = 12


def protect(secret: bytes, entropy: bytes) -> bytes:
    """Encrypt `secret`, making the key file on the first call.

    Raises:
        SealError: The key file is unusable or couldn't be made.
    """
    path = linux_key.default_key_path()
    key = linux_key.read_key(path) or linux_key.create_key(path)
    nonce = os.urandom(NONCE_BYTES)
    return VERSION + nonce + AESGCM(key).encrypt(nonce, secret, VERSION + entropy)


def unprotect(blob: bytes, entropy: bytes) -> bytes:
    """Decrypt a blob made by `protect`. Never makes a key.

    Raises:
        SealError: No or unusable key file, another key, a corrupt blob or
            different entropy.
    """
    key = linux_key.read_key(linux_key.default_key_path())
    if key is None:
        raise SealError("there is no cookie key file")
    nonce, sealed = blob[1 : 1 + NONCE_BYTES], blob[1 + NONCE_BYTES :]
    if not blob.startswith(VERSION) or len(nonce) != NONCE_BYTES:
        raise SealError("not a sealed cookie file")
    try:
        return AESGCM(key).decrypt(nonce, sealed, VERSION + entropy)
    except (InvalidTag, ValueError):
        raise SealError("the sealed cookie file doesn't open with this key") from None
