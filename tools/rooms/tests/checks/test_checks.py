"""Tests for the shared field checks (accept and refuse tables)."""

import base64

import pytest

from signal_rooms.checks import (
    MAX_SAFE_INT,
    CheckError,
    any_object,
    b64_field,
    check_object,
    hex_field,
    int_field,
    list_field,
    nullable,
    object_field,
    one_of,
    text_field,
)

HEX = "ab" * 32
GOOD_B64 = base64.b64encode(b"abcd").decode()  # "YWJjZA=="
OBJ = object_field({"n": int_field()}, {"t": text_field(5)})


@pytest.mark.parametrize(
    ("check", "value", "ok"),
    [
        (hex_field(), HEX, True),
        (hex_field(), HEX.upper(), False),
        (hex_field(), "ab", False),
        (int_field(), 5, True),
        (int_field(), True, False),
        (int_field(), -1, False),
        (int_field(), MAX_SAFE_INT + 1, False),
        (text_field(5), "hello", True),
        (text_field(5), "a\nb", False),
        (text_field(5), "a‮b", False),
        (text_field(5), " hi", False),
        (text_field(5), "toolong", False),
        (text_field(5, r"[a-z]+"), "AB", False),
        (b64_field(10), GOOD_B64, True),
        (b64_field(10), "YWJjZA", False),  # no padding
        (b64_field(10), "YWJjZB==", False),  # non-zero trailing bits
        (b64_field(3), GOOD_B64, False),
        (b64_field(10, exact_bytes=3), GOOD_B64, False),
        (list_field(int_field(), 3), [1, 2], True),
        (list_field(int_field(), 1), [1, 2], False),
        (list_field(int_field(), 3, unique=True), [1, 1], False),
        (list_field(int_field(), 3), [1, "x"], False),
        (OBJ, {"n": 1}, True),
        (OBJ, {}, False),
        (OBJ, {"n": 1, "extra": 1}, False),
        (OBJ, {"n": 1, "t": "toolong"}, False),
        (nullable(int_field()), None, True),
        (one_of(1, "a"), 1, True),
        (one_of(1), True, False),
        (any_object(), {1: 2}, False),
    ],
)
def test_field_checks_accept_and_refuse(check, value, ok):
    assert (check(value) is None) is ok


def test_check_object_names_the_bad_field():
    with pytest.raises(CheckError, match=r"frame: n: must be a whole number"):
        check_object({"n": "x"}, {"n": int_field()}, what="frame")
    assert check_object({"n": 1}, {"n": int_field()}) == {"n": 1}
