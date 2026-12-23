"""Weak author keys: under one, a signature fits any body, so anyone could sign as that member.

The first test proves the refused list from the curve itself; the second is the public check.
"""

import base64

import pytest
from fakes import ed_nonce

from signal_rooms.checks import SMALL_ORDER_KEYS
from signal_rooms.signing import RecordError, verify_record

P = ed_nonce._P
SIGN_BIT = 1 << 255
IDENTITY = (0, 1)


def _point(raw: bytes) -> tuple[int, int]:
    """The curve point an encoding names, reducing a y written as p or more (RFC 8032 5.1.3)."""
    number = int.from_bytes(raw, "little")
    y = (number % SIGN_BIT) % P
    square = (y * y - 1) * pow(ed_nonce._D * y * y + 1, -1, P) % P
    x = pow(square, (P + 3) // 8, P)
    if (x * x - square) % P:
        x = x * pow(2, (P - 1) // 4, P) % P
    assert (x * x - square) % P == 0, "not on the curve"
    if x & 1 != number // SIGN_BIT:
        x = -x % P
    return x, y


def _multiples(point: tuple[int, int]) -> list[tuple[int, int]]:
    """1 to 8 times `point`."""
    total, found = IDENTITY, []
    for _ in range(8):
        total = ed_nonce._add(total, point)
        found.append(total)
    return found


def _encodings(point: tuple[int, int]) -> set[bytes]:
    """Every 32 bytes that name `point`: y or y+p if it fits, either sign bit when x is 0."""
    x, y = point
    signs = (0, 1) if x == 0 else (x & 1,)
    return {
        (written + sign * SIGN_BIT).to_bytes(32, "little")
        for written in (y, y + P)
        if written < SIGN_BIT
        for sign in signs
    }


def test_the_refused_list_is_exactly_the_points_of_small_order():
    points = [_point(raw) for raw in SMALL_ORDER_KEYS]
    assert all(_multiples(point)[-1] == IDENTITY for point in points)  # 8 times each is nothing
    # A point of order 8 generates all eight of them: nothing is left out of the list.
    generator = next(p for p in points if _multiples(p)[3] != IDENTITY)
    torsion = set(_multiples(generator))
    assert len(torsion) == 8
    assert set().union(*map(_encodings, torsion)) == SMALL_ORDER_KEYS


def _off_curve_and_long() -> list[bytes]:
    # y=2 has no x; p+3 is y=3 written the long way (y>=p, not a small-order point).
    return [(2).to_bytes(32, "little"), (P + 3).to_bytes(32, "little")]


@pytest.mark.parametrize("author", sorted(SMALL_ORDER_KEYS) + _off_curve_and_long(), ids=bytes.hex)
def test_a_weak_or_malformed_author_key_is_refused(author):
    # R = the identity and s = 0: under the identity key this "signs" every body.
    forged = (1).to_bytes(32, "little") + bytes(32)
    record = {
        "alg": "ed25519",
        "v": 1,
        "kind": "room_log",
        "author": author.hex(),
        "body": {"anything": 1},
        "sig": base64.b64encode(forged).decode(),
    }
    with pytest.raises(RecordError, match="record author"):
        verify_record(record, "room_log")
