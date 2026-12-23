"""Checked reads of rcs.toml values: tables with known keys only, and bounded numbers.

Shared by settings.py and notify_settings.py, so every section is read by the
same strict rules.
"""


class ConfigError(ValueError):
    """rcs.toml is unreadable or breaks a rule. The message names the key."""


def read_table(raw: dict, name: str, allowed: frozenset[str]) -> dict:
    """The `[name]` table of `raw` ({} when missing), refusing keys not in `allowed`.

    Raises:
        ConfigError: It isn't a table, or has an unknown key.
    """
    value = raw.get(name, {})
    if not isinstance(value, dict):
        raise ConfigError(f"[{name}] must be a table")
    refuse_unknown(value, allowed, f"{name}.")
    return value


def refuse_unknown(table: dict, allowed: frozenset[str], prefix: str) -> None:
    """Raise ConfigError naming the first key of `table` not in `allowed`."""
    unknown = sorted(set(table) - allowed)
    if unknown:
        raise ConfigError(f"unknown key {prefix}{unknown[0]} in rcs.toml")


def read_number(table: dict, key: str, default: float, bounds: tuple[float, float]) -> float:
    """`table[key]` as a float within `bounds` (inclusive), or `default` when missing.

    Raises:
        ConfigError: Not a number, or out of bounds.
    """
    value = table.get(key, default)
    # bool is an int subclass; `true` is never a valid number here.
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ConfigError(f"{key} must be a number")
    if not bounds[0] <= value <= bounds[1]:
        raise ConfigError(f"{key} must be between {bounds[0]:g} and {bounds[1]:g}")
    return float(value)


def read_bool(table: dict, key: str, default: bool) -> bool:
    """`table[key]` as a bool, or `default` when missing.

    Raises:
        ConfigError: Not true or false.
    """
    value = table.get(key, default)
    if not isinstance(value, bool):
        raise ConfigError(f"{key} must be true or false")
    return value
