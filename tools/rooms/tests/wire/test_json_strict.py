"""Strict JSON loading refuses everything a second parser could read differently."""

import pytest

from signal_rooms.wire import JsonError, loads_strict


@pytest.mark.parametrize(
    "raw",
    [
        b'{"a":1,"a":2}',
        b"1.5",
        b"NaN",
        b"Infinity",
        "{}".encode("utf-16"),
        b"\xff\xfe\xfd",
        b"1" * 5000,
        b"[" * 100_000,
        b'"\\ud800"',
    ],
    ids=[
        "dup-key",
        "float",
        "nan",
        "infinity",
        "utf16",
        "bad-utf8",
        "huge-int",
        "deep",
        "lone-surrogate",
    ],
)
def test_loads_strict_refuses(raw: bytes) -> None:
    with pytest.raises(JsonError):
        loads_strict(raw)
