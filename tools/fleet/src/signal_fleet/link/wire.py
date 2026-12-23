"""Turning the move's dataclasses into JSON and back, strictly, by their type hints.

Reading the hints means a field added to a shape travels with no change here.
"""

import dataclasses
import types
import typing
from typing import Any, Union

from signal_fleet.errors import Refused


def encode(value: Any) -> Any:
    """A dataclass as JSON-ready data."""
    return dataclasses.asdict(value)


def decode[T](shape: type[T], data: Any) -> T:
    """`data` from the other PC as a `shape`.

    Raises:
        Refused: it isn't exactly that shape.
    """
    if dataclasses.is_dataclass(shape):
        hints = typing.get_type_hints(shape)
        if not isinstance(data, dict) or set(data) != set(hints):
            raise _malformed()
        return shape(**{name: decode(hint, data[name]) for name, hint in hints.items()})
    origin, args = typing.get_origin(shape), typing.get_args(shape)
    if origin in (Union, types.UnionType):
        if data is None and type(None) in args:
            return None
        return decode(next(arg for arg in args if arg is not type(None)), data)
    if origin is tuple:
        return _decode_tuple(args, data)
    if origin is dict:
        if not isinstance(data, dict):
            raise _malformed()
        return {decode(args[0], key): decode(args[1], item) for key, item in data.items()}
    # `type(...) is` so that a bool never passes for a number.
    if type(data) is shape:
        return data
    raise _malformed()


def _decode_tuple(args: tuple, data: Any) -> tuple:
    if not isinstance(data, list):
        raise _malformed()
    if len(args) == 2 and args[1] is Ellipsis:
        return tuple(decode(args[0], item) for item in data)
    if len(data) != len(args):
        raise _malformed()
    return tuple(decode(arg, item) for arg, item in zip(args, data, strict=True))


def _malformed() -> Refused:
    # No values in the words: they may be paths or worse.
    return Refused("the other PC sent something fleet can't read; are both on the same version?")
