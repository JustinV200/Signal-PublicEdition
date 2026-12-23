"""Pairing by a typed code: each side proves it knows it, and a session token comes of it."""

import base64
import hashlib
import hmac
import secrets
import threading
from collections.abc import Callable

PROTOCOL = 1
CODE_BYTES = 10  # 80 bits: 16 base32 characters
NONCE_BYTES = 16
MAX_BAD_PROOFS = 5
OLD_LABEL = b"fleet old\0"
NEW_LABEL = b"fleet new\0"
SESSION_LABEL = b"fleet session\0"


def new_code() -> str:
    """A fresh code as the owner sees it: four groups of four."""
    text = base64.b32encode(secrets.token_bytes(CODE_BYTES)).decode("ascii")
    return "-".join(text[i : i + 4] for i in range(0, len(text), 4))


def normalize(code: str) -> str:
    """The code without case, spaces and dashes."""
    return "".join(code.split()).replace("-", "").upper()


def keyed(code: str, label: bytes, server_nonce: str, client_nonce: str) -> str:
    """HMAC-SHA256 of `label` and both nonces under the code, as hex."""
    message = label + f"{server_nonce}{client_nonce}".encode()
    return hmac.new(normalize(code).encode(), message, hashlib.sha256).hexdigest()


def same(left: str, right: str) -> bool:
    """Constant-time comparison that takes any text."""
    return hmac.compare_digest(left.encode("utf-8", "replace"), right.encode("utf-8", "replace"))


class Gate:
    """The new PC's side: the code on screen, one nonce, and the one live session."""

    def __init__(self, show: Callable[[str], None]) -> None:
        """`show` is called with every new code, the first one included."""
        self._show = show
        self._lock = threading.Lock()
        self._nonce: str | None = None
        self._session: str | None = None
        self._renew()

    def _renew(self) -> None:
        self.code = new_code()
        self._bad = 0
        self._show(self.code)

    def hello(self) -> str:
        """A nonce for the next pairing; the previous one stops working."""
        with self._lock:
            self._nonce = secrets.token_hex(NONCE_BYTES)
            return self._nonce

    def pair(self, client_nonce: str, proof: str) -> str | None:
        """The reply's proof if `proof` shows the code, else None. A session replaces the last."""
        with self._lock:
            nonce, self._nonce = self._nonce, None
            if nonce is None:
                return None
            if not same(proof, keyed(self.code, OLD_LABEL, nonce, client_nonce)):
                self._bad += 1
                if self._bad >= MAX_BAD_PROOFS:
                    self._renew()
                return None
            self._session = keyed(self.code, SESSION_LABEL, nonce, client_nonce)
            return keyed(self.code, NEW_LABEL, nonce, client_nonce)

    def admits(self, token: str | None) -> bool:
        """Whether `token` is the live session's."""
        with self._lock:
            return self._session is not None and token is not None and same(token, self._session)
