"""What the log store needs from a signed record, without importing the signing package.

The store takes a verifier callable, so signing stays swappable and tests use a stub. U01's
`functools.partial(verify_record, kind=LOG_KIND)` fits `VerifyRecord` exactly.
"""

from collections.abc import Callable, Mapping
from typing import Any, Protocol

# The signing kind (domain) of every log entry; it stops a record of another kind being replayed.
LOG_KIND = "room_log"


class VerifiedRecord(Protocol):
    """A record whose signature has been checked. U01's SignedRecord satisfies this."""

    @property
    def hash(self) -> str:
        """64 hex: sha256 of the canonical record without its signature."""
        ...

    @property
    def author(self) -> str:
        """64 hex Ed25519 public key of the signer."""
        ...

    @property
    def kind(self) -> str:
        """The signing kind."""
        ...

    @property
    def body(self) -> dict[str, Any]:
        """The signed body."""
        ...

    def to_json(self) -> dict[str, Any]:
        """The record as it goes on the wire and to disk."""
        ...


# Checks a record's shape and signature; raises ValueError on a bad record.
VerifyRecord = Callable[[Mapping[str, Any]], VerifiedRecord]
