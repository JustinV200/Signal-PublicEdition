"""Encrypt the cookie file for this user: DPAPI on Windows, a key file's AES-GCM on Linux.

Each backend is imported on first use, so neither platform loads the other's.
"""

import sys
from types import ModuleType


def protect(secret: bytes, entropy: bytes) -> bytes:
    """Encrypt `secret` for this user, bound to `entropy`.

    Raises:
        SealError: It couldn't be encrypted.
    """
    return _backend().protect(secret, entropy)


def unprotect(blob: bytes, entropy: bytes) -> bytes:
    """Decrypt a blob made by `protect` with the same entropy.

    Raises:
        SealError: Wrong user or key, corrupt blob or different entropy.
    """
    return _backend().unprotect(blob, entropy)


def _backend() -> ModuleType:
    if sys.platform == "win32":
        from browser_tool.cookie_store import dpapi

        return dpapi
    from browser_tool.cookie_store import linux_seal

    return linux_seal
