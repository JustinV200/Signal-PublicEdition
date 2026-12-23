"""Ed25519 signing with a random nonce: a second valid signature over the same bytes. Test only.

Honest libraries derive the nonce from the key and the message, so they always give the same
signature. A key holder need not, and this is that signer (pure Python, not constant time).
"""

import hashlib
import secrets

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

# The curve's constants and base point, as RFC 8032 section 5.1 gives them.
_P = 2**255 - 19
_ORDER = 2**252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, -1, _P) % _P
_BASE = (
    15112221349535400772501151409588531511454012693041857206046113283949847762202,
    46316835694926478169428394003475163141307993866256225615783033603165251855960,
)
_Point = tuple[int, int]


def _add(first: _Point, second: _Point) -> _Point:
    """The sum of two points on the curve."""
    (x1, y1), (x2, y2) = first, second
    cross = _D * x1 * x2 * y1 * y2 % _P
    x = (x1 * y2 + x2 * y1) * pow(1 + cross, -1, _P)
    y = (y1 * y2 + x1 * x2) * pow(1 - cross, -1, _P)
    return x % _P, y % _P


def _encoded_multiple(scalar: int) -> bytes:
    """`scalar` times the base point, in the 32-byte wire form."""
    total, step = (0, 1), _BASE
    while scalar:
        if scalar & 1:
            total = _add(total, step)
        step = _add(step, step)
        scalar >>= 1
    x, y = total
    return (y | (x & 1) << 255).to_bytes(32, "little")


def sign(key: Ed25519PrivateKey, message: bytes) -> bytes:
    """A valid 64-byte signature of `message` by `key`, different on every call."""
    seed = key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    clamped = bytearray(hashlib.sha512(seed).digest()[:32])
    clamped[0] &= 248
    clamped[31] = (clamped[31] & 127) | 64
    secret = int.from_bytes(clamped, "little")
    nonce = secrets.randbelow(_ORDER)
    commitment = _encoded_multiple(nonce)
    digest = hashlib.sha512(commitment + public + message).digest()
    challenge = int.from_bytes(digest, "little") % _ORDER
    return commitment + ((nonce + challenge * secret) % _ORDER).to_bytes(32, "little")
