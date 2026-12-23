"""Seal a password: AES-256-GCM under the key file (key.py).

Copied from the browser tool's cookie_store/linux_seal.py. Blob: a version byte, a
12-byte nonce, then the ciphertext. The version byte and the entropy (the site's
host) are authenticated, so a blob moved to another host won't open. No keyring:
an unattended run would hang on its prompt.
"""

import os

from jobhunt_tool.accounts import key as key_file
from jobhunt_tool.accounts.key import SealError

VERSION = b"\x01"
NONCE_BYTES = 12


def protect(secret: bytes, entropy: bytes) -> bytes:
    """Encrypt `secret`, making the key file on the first call.

    Raises:
        SealError: The key file is unusable or couldn't be made.
    """
    # Imported here: cryptography is installed on Linux only.
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    path = key_file.default_key_path()
    key = key_file.read_key(path) or key_file.create_key(path)
    nonce = os.urandom(NONCE_BYTES)
    return VERSION + nonce + AESGCM(key).encrypt(nonce, secret, VERSION + entropy)


def unprotect(blob: bytes, entropy: bytes) -> bytes:
    """Decrypt a blob made by `protect`. Never makes a key.

    Raises:
        SealError: No or unusable key file, another key, a corrupt blob or
            different entropy.
    """
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    key = key_file.read_key(key_file.default_key_path())
    if key is None:
        raise SealError("there is no key file")
    nonce, sealed = blob[1 : 1 + NONCE_BYTES], blob[1 + NONCE_BYTES :]
    if not blob.startswith(VERSION) or len(nonce) != NONCE_BYTES:
        raise SealError("not a sealed password")
    try:
        return AESGCM(key).decrypt(nonce, sealed, VERSION + entropy)
    except (InvalidTag, ValueError):
        raise SealError("the sealed password doesn't open with this key") from None
