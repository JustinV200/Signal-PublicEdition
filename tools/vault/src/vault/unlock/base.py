"""The `Unlocker` interface: how the vault gets its key-encryption key (KEK) from a human.

Every fill and every `vault add` asks an unlocker for the KEK, uses it to unwrap
the data key once, and wipes both. On Windows there is no unlock window: the
owner is asked each time. On Linux the passphrase unlocker keeps the KEK for one
desktop login. Which provider a vault uses is fixed at `vault init` and bound
into the wrapped data key's AAD, so it can't be silently downgraded.
"""

import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

PROVIDER_HELLO = "hello"
PROVIDER_PASSPHRASE = "passphrase"
PROVIDERS = (PROVIDER_HELLO, PROVIDER_PASSPHRASE)
# What `vault init` uses unless told otherwise.
DEFAULT_PROVIDER = PROVIDER_HELLO if sys.platform == "win32" else PROVIDER_PASSPHRASE


class UnlockError(Exception):
    """The owner cancelled, the factor was unavailable or wrong, or the params were invalid."""


@dataclass(frozen=True)
class Enrollment:
    """What `Unlocker.enroll` produces at `vault init`.

    Attributes:
        unlock_params: JSON-safe, non-secret parameters stored in the vault file and
            handed back to `derive_kek` later (e.g. scrypt costs, a DPAPI blob).
        kek: The key-encryption key, as a bytearray the caller wipes.
    """

    unlock_params: dict[str, Any]
    kek: bytearray


class Unlocker(Protocol):
    """Turns a human factor plus the per-vault challenge into the KEK."""

    provider: str

    async def enroll(self, challenge: bytes) -> Enrollment:
        """Set up the factor for a new vault and return its params and first KEK.

        Raises:
            UnlockError: The factor is unavailable or the owner cancelled.
        """
        ...

    async def derive_kek(self, challenge: bytes, unlock_params: Mapping[str, Any]) -> bytearray:
        """Ask the owner for the factor and derive the KEK (caller wipes it).

        Raises:
            UnlockError: Cancelled, unavailable, or invalid params.
        """
        ...

    async def derive_again(
        self, challenge: bytes, unlock_params: Mapping[str, Any]
    ) -> bytearray | None:
        """Called when the last KEK didn't open the data key: another one to try, or None.

        Raises:
            UnlockError: The owner cancelled or the factor is unavailable.
        """
        ...

    async def remember(self, challenge: bytes, kek: bytearray) -> None:
        """Called once `kek` has opened the data key; must not raise."""
        ...
