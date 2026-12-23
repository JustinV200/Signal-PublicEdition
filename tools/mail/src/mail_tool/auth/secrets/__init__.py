"""The secret store: protect / unprotect for the refresh tokens at rest.

DPAPI on Windows, keyring + AES-GCM on Linux. A copy of packages/googleauth's
secrets/ (plan decision D2: tools stay standalone, so nothing is imported from there).
Blobs from the old auth/dpapi.py (plain DPAPI) still decrypt.
"""

from mail_tool.auth.secrets.errors import SecretStoreError
from mail_tool.auth.secrets.store import protect, unprotect

__all__ = ["SecretStoreError", "protect", "unprotect"]
