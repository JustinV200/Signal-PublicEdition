"""The secret store: protect / unprotect for tokens at rest.

DPAPI on Windows, keyring + AES-GCM on Linux.

Not a shared package (plan decision D2): tools/mail keeps its own copy of this design.
"""

from signal_googleauth.secrets.store import protect, unprotect

__all__ = ["protect", "unprotect"]
