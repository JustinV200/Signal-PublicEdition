"""Unlockers: Windows Hello, a passphrase + DPAPI (Windows), and a passphrase per login (Linux).

The concrete unlockers are imported lazily by `unlocker_for`, so importing this
package doesn't load WinRT or tkinter.
"""

from vault.unlock.base import (
    DEFAULT_PROVIDER,
    PROVIDER_HELLO,
    PROVIDER_PASSPHRASE,
    PROVIDERS,
    Enrollment,
    Unlocker,
    UnlockError,
)
from vault.unlock.factory import unlocker_for

__all__ = [
    "DEFAULT_PROVIDER",
    "PROVIDERS",
    "PROVIDER_HELLO",
    "PROVIDER_PASSPHRASE",
    "Enrollment",
    "UnlockError",
    "Unlocker",
    "unlocker_for",
]
