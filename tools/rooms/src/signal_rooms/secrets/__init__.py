"""The secret store: protect / unprotect for the rooms keys at rest.

DPAPI on Windows, keyring + AES-GCM on Linux. A copy of mail's auth/secrets/ (tools stay
standalone, so nothing is imported from there).
"""

from signal_rooms.secrets.errors import SecretStoreError
from signal_rooms.secrets.store import protect, unprotect

__all__ = ["SecretStoreError", "protect", "unprotect"]
