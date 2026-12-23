"""protect / unprotect: the cross-platform secret store for the Google refresh tokens.

Windows uses DPAPI (windows_dpapi.py), byte-for-byte the old format, so saved
tokens still decrypt. Everywhere else uses AES-256-GCM with a key from the
keyring or its fallback file (linux_keyring.py). The caller's entropy is the
GCM associated data (after the version byte), so a blob made for one tool won't
open for another. Decrypting never creates a key.

Linux blob layout: FORMAT_VERSION (1 byte) | nonce (12 bytes) | ciphertext + 16-byte tag.
"""

import os
import sys

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from keyring.errors import NoKeyringError

from mail_tool.auth.secrets import linux_keyring, windows_dpapi
from mail_tool.auth.secrets.errors import SecretStoreError

IS_WINDOWS = sys.platform == "win32"
FORMAT_VERSION = b"\x01"
NONCE_SIZE_BYTES = 12  # the GCM standard; random per blob
TAG_SIZE_BYTES = 16
HEADER_SIZE_BYTES = len(FORMAT_VERSION) + NONCE_SIZE_BYTES


def protect(secret: bytes, entropy: bytes) -> bytes:
    """Encrypt `secret` so only this user, on this machine's store, can decrypt it.

    Args:
        secret: The bytes to protect.
        entropy: Tool-specific bytes that must match on unprotect.

    Returns:
        The opaque blob (safe to store on disk).

    Raises:
        SecretStoreError: Encryption failed, or the key couldn't be read or made.
    """
    if IS_WINDOWS:
        return windows_dpapi.protect(secret, entropy)
    nonce = os.urandom(NONCE_SIZE_BYTES)
    sealed = AESGCM(linux_keyring.linux_key()).encrypt(nonce, secret, FORMAT_VERSION + entropy)
    return FORMAT_VERSION + nonce + sealed


def unprotect(blob: bytes, entropy: bytes) -> bytes:
    """Decrypt a blob made by `protect`.

    Args:
        blob: The stored blob.
        entropy: The same entropy given to `protect`.

    Returns:
        The secret.

    Raises:
        SecretStoreError: Wrong user or key, no key yet, tampered or corrupt blob,
            different entropy, the keyring can't be reached, or the keyring refused (locked).
    """
    if IS_WINDOWS:
        return windows_dpapi.unprotect(blob, entropy)
    if len(blob) < HEADER_SIZE_BYTES + TAG_SIZE_BYTES or blob[:1] != FORMAT_VERSION:
        raise SecretStoreError("The encrypted blob is corrupt or from another format.")
    nonce, sealed = blob[1:HEADER_SIZE_BYTES], blob[HEADER_SIZE_BYTES:]
    found_a_key = False
    # Try the keyring key, then the file key: AES-GCM fails cleanly on a wrong one, and
    # this keeps blobs readable when the keyring was unreachable when they were sealed.
    try:
        for key in linux_keyring.find_keys():
            found_a_key = True
            try:
                return AESGCM(key).decrypt(nonce, sealed, FORMAT_VERSION + entropy)
            except InvalidTag:
                continue
    except NoKeyringError:
        raise SecretStoreError(
            "The keyring can't be reached (and no key file opens this blob)."
        ) from None
    if not found_a_key:
        raise SecretStoreError("No key yet: nothing on this machine was encrypted here.")
    raise SecretStoreError("The blob was tampered with or uses another key.")
