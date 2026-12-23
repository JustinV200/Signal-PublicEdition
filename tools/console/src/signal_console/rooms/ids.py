"""Shapes of the rooms daemon's ids, checked before one goes into a call or a reply."""

_HEX_DIGITS = frozenset("0123456789abcdef")


def is_hex(value: object, length: int) -> bool:
    """Whether `value` is exactly `length` lowercase hex characters. Never raises."""
    return isinstance(value, str) and len(value) == length and _HEX_DIGITS.issuperset(value)
