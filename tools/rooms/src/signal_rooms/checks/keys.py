"""Which 32 bytes are a usable Ed25519 public key: identity keys, device (node) ids, pass keys.

Part of checks/. The signature library takes any 32 bytes, and under a key of small order one
signature verifies for any message (with `01 00..00`, anyone can sign as that member). So every
key is checked here where its record is verified and where it first comes from someone else.
Public values only: none of this needs to run in constant time.
"""

from functools import lru_cache

from signal_rooms.checks.fields import Check
from signal_rooms.checks.primitives import is_hex

# The curve's field prime and constant, RFC 8032 section 5.1.
_P = 2**255 - 19
_D = -121665 * pow(121666, -1, _P) % _P

# The curve points of small order (1, 2, 4 and 8), in every way their y can be written in 255
# bits. libsodium refuses the same seven values (`ge25519_has_small_order`). The test proves
# from the curve equation that these, with either sign bit, are all of them.
SMALL_ORDER_Y = (
    "0100000000000000000000000000000000000000000000000000000000000000",  # y=1, the identity
    "ecffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f",  # y=-1, order 2
    "0000000000000000000000000000000000000000000000000000000000000000",  # y=0, order 4
    "26e8958fc2b227b045c3f489f2ef98f0d5dfac05d3c63339b13802886d53fc05",  # order 8
    "c7176a703d4dd84fba3c0b760d10670f2a2053fa2c39ccc64ec7fd7792ac037a",  # order 8
    "edffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f",  # y=0 written as p
    "eeffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff7f",  # y=1 written as p+1
)
# The top bit of the last byte is the sign of x, so each y has two encodings.
SMALL_ORDER_KEYS = frozenset(
    raw[:31] + bytes([raw[31] | sign])
    for raw in map(bytes.fromhex, SMALL_ORDER_Y)
    for sign in (0, 0x80)
)


# Cached: one room's records name the same few keys over and over. The answer depends only on
# the bytes, and the bound keeps a flood of made-up keys from growing it.
@lru_cache(maxsize=4096)
def public_key_problem(raw: bytes) -> str | None:
    """Why these 32 bytes aren't a usable Ed25519 public key, in words, or None."""
    if len(raw) != 32:
        return "isn't 32 bytes"
    if raw in SMALL_ORDER_KEYS:
        return "is a weak key (small order)"
    y = int.from_bytes(raw, "little") & ((1 << 255) - 1)
    if y >= _P:
        return "isn't written canonically"
    # On the curve, x^2 = (y^2-1)/(d*y^2+1); that has a root only if the product of the two
    # is zero or a square (Euler's criterion).
    product = (y * y - 1) * (_D * y * y + 1) % _P
    if pow(product, (_P - 1) // 2, _P) == _P - 1:
        return "isn't a point on the curve"
    return None


def key_field() -> Check:
    """64 lowercase hex characters that are a usable Ed25519 public key."""

    def check(value: object) -> str | None:
        if not is_hex(value):
            return "must be 64 lowercase hex characters"
        return public_key_problem(bytes.fromhex(str(value)))

    return check
