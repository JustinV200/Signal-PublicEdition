"""The join pass: what ties a join_request or invite_accept to the code or invite it uses.

Part of log/rules. A code_create or invite entry commits a pass key. When a joiner proves the
code (or the invitee asks), the author's daemon signs a pass over (room, ref, joiner, endpoint,
ts) with that key's private half, which never leaves memory. The join entry carries the
signature and must use the pass's ts, so a join can't be dated onto a dead code, can't use
another code's pass and can't name another device. The pass isn't a log entry and the pass key
isn't the identity key, so "humans only sign" holds.
"""

import base64
import binascii
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from signal_rooms.signing import canonical_bytes

PASS_DOMAIN = b"signal-rooms join pass v1\x00"
BAD_PASS = "the join pass doesn't match its code or invite"

# (pass key, joiner key, join entry body) -> a problem in words, or None when the pass is good.
PassCheck = Callable[[str, str, Mapping[str, Any]], str | None]


@dataclass(frozen=True)
class PassClaim:
    """What a pass vouches for: `joiner` may use `ref` (code_create or invite hash) at `ts`."""

    room: str
    ref: str
    joiner: str
    endpoint: str
    ts: int

    def to_bytes(self) -> bytes:
        """The bytes the pass key signs."""
        return PASS_DOMAIN + canonical_bytes(asdict(self))


def claim_of(author: str, body: Mapping[str, Any]) -> PassClaim:
    """The claim a join_request or invite_accept entry makes (`author` is the joiner)."""
    ref = body["via"] if body["op"] == "join_request" else body["invite"]
    return PassClaim(body["room"], ref, author, body["endpoint"], body["ts"])


def sign_pass(key: Ed25519PrivateKey, claim: PassClaim) -> str:
    """The pass signature (standard base64 of 64 bytes) over `claim`."""
    return base64.b64encode(key.sign(claim.to_bytes())).decode("ascii")


def check_join_pass(pass_key: str, author: str, body: Mapping[str, Any]) -> str | None:
    """Why the entry's `pass_sig` isn't a good pass under `pass_key`, else None. Never raises."""
    try:
        public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(pass_key))
        sig = base64.b64decode(body["pass_sig"], validate=True)
        public.verify(sig, claim_of(author, body).to_bytes())
    except (InvalidSignature, ValueError, binascii.Error, KeyError, TypeError):
        return BAD_PASS
    return None
