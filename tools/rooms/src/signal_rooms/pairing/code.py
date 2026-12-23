"""Join codes: `PPPPP-SSSSSS` in Crockford base32, made, shown and parsed here.

Part of pairing/. The public part (5 chars, 25 bits) names the rendezvous; the secret part
(6 chars, 30 bits) only ever enters the PAKE. Presets and limits for how long a code lives are
here too, so the host and the UI agree.
"""

import secrets
from dataclasses import dataclass

from signal_rooms.pairing.errors import PairingError

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
PUBLIC_CHARS = 5
SECRET_CHARS = 6
EXPIRY_PRESETS_S = (900, 3600, 86400)
DEFAULT_EXPIRY_S = 86400
MAX_EXPIRY_S = 86400
# The sidecar's rendezvous cap.
MAX_OPEN_CODES = 16
# What people mistype: O looks like 0, I and L like 1 (Crockford's own rule).
_LOOKALIKES = str.maketrans({"O": "0", "I": "1", "L": "1"})


@dataclass(frozen=True)
class JoinCode:
    """A code's two parts; `text` is the canonical `PPPPP-SSSSSS`."""

    public: str
    secret: str

    @property
    def text(self) -> str:
        """The code as shown to people and fed to the PAKE."""
        return f"{self.public}-{self.secret}"


def new_code() -> JoinCode:
    """A fresh random code (from the OS CSPRNG)."""
    pick = lambda n: "".join(secrets.choice(ALPHABET) for _ in range(n))  # noqa: E731
    return JoinCode(pick(PUBLIC_CHARS), pick(SECRET_CHARS))


def parse_code(text: str) -> JoinCode:
    """Read a typed code: whitespace and hyphens ignored, case folded, O/I/L mapped.

    Raises:
        PairingError: reason "format" unless exactly 11 alphabet characters remain.
    """
    if not isinstance(text, str):
        raise PairingError("format", "that isn't a code")
    cleaned = "".join(text.split()).replace("-", "").upper().translate(_LOOKALIKES)
    if len(cleaned) != PUBLIC_CHARS + SECRET_CHARS or not set(cleaned) <= set(ALPHABET):
        raise PairingError("format", "a code looks like ABCDE-FGHJKM")
    return JoinCode(cleaned[:PUBLIC_CHARS], cleaned[PUBLIC_CHARS:])
