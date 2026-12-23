"""Tests for canonical_bytes: stable bytes, and unsignable values refused."""

import pytest

from signal_rooms.signing import RecordError, canonical_bytes


def test_canonical_is_order_and_whitespace_free():
    one = canonical_bytes({"b": [1, {"y": 1, "x": 2}], "a": "é"})
    two = canonical_bytes({"a": "é", "b": [1, {"x": 2, "y": 1}]})
    assert one == two == '{"a":"é","b":[1,{"x":2,"y":1}]}'.encode()


def _deep(levels: int) -> object:
    value: object = 1
    for _ in range(levels):
        value = [value]
    return value


@pytest.mark.parametrize(
    "value",
    [1.5, float("nan"), (1, 2), b"x", {1: "a"}, 2**53, -(2**53), "\ud800", _deep(33)],
)
def test_unsignable_values_are_refused(value):
    with pytest.raises(RecordError):
        canonical_bytes({"v": value})
