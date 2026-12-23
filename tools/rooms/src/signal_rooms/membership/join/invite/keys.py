"""The invite pass keys: memory only, so an invite stops working when this daemon restarts.

Part of membership/join/invite. An `invite` log entry commits a pass key's public half; the
private half lives here until the invite expires (D1, D4). It is never written to disk.
"""

import threading
from dataclasses import dataclass, field

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


@dataclass(frozen=True)
class InviteKey:
    """One invite's pass key and what it may sign for."""

    pass_key: Ed25519PrivateKey = field(repr=False)
    room: str
    invitee: str  # the identity key the pass may be signed for
    expires: int


class InviteKeys:
    """Thread-safe map from an invite entry hash to its key."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._keys: dict[str, InviteKey] = {}

    def add(self, invite: str, key: InviteKey) -> None:
        """Keep `key` for the invite entry `invite`."""
        with self._lock:
            self._keys[invite] = key

    def get(self, invite: str) -> InviteKey | None:
        """The key for `invite`, or None."""
        with self._lock:
            return self._keys.get(invite)

    def sweep(self, now: float) -> int:
        """Forget keys whose invite has expired; returns how many went."""
        with self._lock:
            dead = [h for h, key in self._keys.items() if key.expires < now]
            for invite in dead:
                del self._keys[invite]
            return len(dead)
