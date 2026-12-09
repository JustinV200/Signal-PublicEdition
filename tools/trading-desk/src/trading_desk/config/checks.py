"""Small validators for config.toml values. Each names the offending key in its ConfigError.

`where` is the dotted path of the value (e.g. "books[0].pot") so a bad config
points straight at the line to fix.
"""

from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from typing import Any

# Dollar amounts carry at most this many decimal places (whole cents).
CENT_PLACES = 2


class ConfigError(ValueError):
    """config.toml is unreadable or breaks a rule. The message names the key."""


def wrong_type(where: str, expected: str, value: object) -> ConfigError:
    """The error for a value of the wrong shape, naming only its type, never the value: it
    may be a key, and the daemon logs a config error before it knows the secrets to mask.

    Args:
        where: The value's dotted path.
        expected: What it must be, e.g. "a table".
        value: The offending value (only its type name is used).

    Returns:
        The ConfigError, for the caller to raise.
    """
    return ConfigError(f"config: {where} must be {expected}, got {type(value).__name__}")


def table(raw: dict[str, Any], key: str, where: str) -> dict[str, Any]:
    """raw[key] as a table ({} when missing).

    Raises:
        ConfigError: The value is there but isn't a table.
    """
    value = raw.get(key, {})
    if not isinstance(value, dict):
        raise wrong_type(_join(where, key), "a table", value)
    return value


def reject_unknown(raw: dict[str, Any], known: Iterable[str], where: str) -> None:
    """Raise ConfigError when raw has keys outside known (typos would silently do nothing)."""
    unknown = sorted(set(raw) - set(known))
    if unknown:
        label = where or "top level"
        raise ConfigError(f"config: unknown key(s) in {label}: {', '.join(unknown)}")


def number(value: object, where: str, minimum: float, maximum: float | None = None) -> float:
    """value as a float if it's an int/float (not a bool) within [minimum, maximum]."""
    bounds = f">= {minimum}" + (f" and <= {maximum}" if maximum is not None else "")
    error = ConfigError(f"config: {where} must be a number {bounds}, got {value!r}")
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise error
    if value < minimum or (maximum is not None and value > maximum):
        raise error
    return float(value)


def money(value: object, where: str, minimum: Decimal = Decimal(0)) -> Decimal:
    """value as an exact Decimal of dollars (number, numeric string or Decimal), <= 2 decimals.

    Floats go through str() first, so a TOML 100.1 becomes Decimal("100.1"), never
    100.0999... (binary floats can't hold cents exactly and would drift the pot cap).
    """
    error = ConfigError(
        f"config: {where} must be a dollar amount >= {minimum} with at most 2 decimals, "
        f"got {value!r}"
    )
    if isinstance(value, bool) or not isinstance(value, int | float | str | Decimal):
        raise error
    try:
        amount = Decimal(str(value).strip())
    except InvalidOperation as invalid:
        raise error from invalid
    if not amount.is_finite() or amount < minimum or amount.as_tuple().exponent < -CENT_PLACES:
        raise error
    return amount


def integer(value: object, where: str, minimum: int) -> int:
    """value if it's an int (not a bool) at or above minimum."""
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ConfigError(f"config: {where} must be an integer >= {minimum}, got {value!r}")
    return value


def string(value: object, where: str, choices: Iterable[str] | None = None) -> str:
    """value if it's a string, and one of choices when they're given."""
    if not isinstance(value, str):
        raise wrong_type(where, "a string", value)
    allowed = list(choices) if choices is not None else None
    if allowed is not None and value not in allowed:
        raise ConfigError(f"config: {where} must be one of {', '.join(allowed)}, got {value!r}")
    return value


def symbols(value: object, where: str) -> frozenset[str]:
    """value as a set of upper-case ticker symbols (a list of non-empty strings)."""
    return frozenset(symbol_list(value, where))


def symbol_list(value: object, where: str) -> tuple[str, ...]:
    """value as upper-case ticker symbols in the given order, repeats dropped (a list of
    non-empty strings)."""
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ConfigError(f"config: {where} must be a list of symbols, got {value!r}")
    return tuple(dict.fromkeys(v.strip().upper() for v in value))


def boolean(value: object, where: str) -> bool:
    """value if it's true or false."""
    if not isinstance(value, bool):
        raise ConfigError(f"config: {where} must be true or false, got {value!r}")
    return value


def _join(where: str, key: str) -> str:
    """The dotted path of key under where."""
    return f"{where}.{key}" if where else key
