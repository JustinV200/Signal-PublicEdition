"""Book: one independently traded pot (spec 7.1), parsed from a [[books]] entry.

Each book has its own Alpaca account (paper or live) and keys, a pot, a set-aside
and a preset. A "custom" book carries its own knobs and limits, laid over the
balanced preset so unset knobs stay sane. Its core (config/core.py) is the part of the
pot code keeps in broad ETFs; the agents trade only the rest.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from types import MappingProxyType
from typing import Any

from trading_desk.config.checks import (
    ConfigError,
    money,
    reject_unknown,
    string,
    table,
    wrong_type,
)
from trading_desk.config.core import parse_core
from trading_desk.config.knobs import (
    CUSTOM_PRESET,
    PRESET_NAMES,
    Preset,
    RiskLimits,
    parse_limits,
    parse_preset,
)
from trading_desk.config.secret import Secret

MODES = ("paper", "live")
# What a custom book starts from before its own knobs apply.
CUSTOM_BASE_PRESET = "balanced"
BOOK_KEYS = (
    "name",
    "mode",
    "key_id",
    "secret_key",
    "pot",
    "set_aside",
    "preset",
    "custom",
    "custom_limits",
    "core_pct",
    "core",
)
ONE_HUNDRED = Decimal(100)


@dataclass(frozen=True)
class Book:
    """One book's settings.

    Attributes:
        name: Unique book name.
        mode: "paper" or "live".
        key_id, secret_key: Alpaca keys for this book's own account (masked in repr).
        pot: Money the book may trade with, exact USD (> 0).
        set_aside: Winnings excluded from the pot cap, exact USD (>= 0).
        preset: One of PRESET_NAMES or "custom".
        custom_preset, custom_limits: The resolved knobs for a custom book; None otherwise.
        core_pct: % of the book value held in the code-managed core (0 = no core).
        core: Core symbol -> its % of the book value; the weights sum to core_pct (read-only).
    """

    name: str
    mode: str
    key_id: Secret
    secret_key: Secret
    pot: Decimal
    set_aside: Decimal
    preset: str
    custom_preset: Preset | None = None
    custom_limits: RiskLimits | None = None
    core_pct: float = 0.0
    core: Mapping[str, float] = field(default_factory=lambda: MappingProxyType({}))

    def core_targets(self, book_value: Decimal) -> dict[str, Decimal]:
        """Each core symbol's target value, exact USD: book value x its weight / 100.

        Args:
            book_value: pot + realized P&L - set-aside (spec 7.1a), from desk.db; a
                negative value counts as 0.
        """
        value = max(book_value, Decimal(0))
        return {s: value * Decimal(str(pct)) / ONE_HUNDRED for s, pct in self.core.items()}


def parse_book(
    raw: object, index: int, presets: Mapping[str, Preset], limits: Mapping[str, RiskLimits]
) -> Book:
    """Validate one [[books]] entry.

    Args:
        raw: The entry as parsed from TOML.
        index: Its position, for error messages.
        presets, limits: The effective preset tables (custom books start from balanced).

    Raises:
        ConfigError: Unknown key, bad mode or preset, non-positive pot, negative set-aside,
            a live book without keys, custom knobs on a non-custom book, or a core whose
            weights don't sum to core_pct.
    """
    where = f"books[{index}]"
    if not isinstance(raw, dict):
        raise wrong_type(where, "a table", raw)
    reject_unknown(raw, BOOK_KEYS, where)
    name = string(raw.get("name", ""), f"{where}.name").strip()
    if not name:
        raise ConfigError(f"config: {where}.name must not be empty")
    preset = string(raw.get("preset", ""), f"{where}.preset", (*PRESET_NAMES, CUSTOM_PRESET))
    core_base = CUSTOM_BASE_PRESET if preset == CUSTOM_PRESET else preset
    core_pct, core = parse_core(raw, core_base, where)
    book = Book(
        name=name,
        mode=string(raw.get("mode", "paper"), f"{where}.mode", MODES),
        key_id=Secret(string(raw.get("key_id", ""), f"{where}.key_id")),
        secret_key=Secret(string(raw.get("secret_key", ""), f"{where}.secret_key")),
        pot=_positive(raw.get("pot"), f"{where}.pot"),
        set_aside=money(raw.get("set_aside", 0), f"{where}.set_aside"),
        preset=preset,
        core_pct=core_pct,
        core=core,
    )
    if book.mode == "live" and not (book.key_id.is_set() and book.secret_key.is_set()):
        raise ConfigError(f"config: {where} is live but key_id/secret_key are empty")
    return _with_custom_knobs(book, raw, presets, limits)


def _with_custom_knobs(
    book: Book, raw: dict[str, Any], presets: Mapping[str, Preset], limits: Mapping[str, RiskLimits]
) -> Book:
    """Resolve [books.custom] / [books.custom_limits]; only a custom book may have them."""
    where = f"book {book.name!r}"
    custom_raw = table(raw, "custom", where)
    limits_raw = table(raw, "custom_limits", where)
    if book.preset != CUSTOM_PRESET:
        if custom_raw or limits_raw:
            raise ConfigError(f"config: {where} has custom knobs but preset {book.preset!r}")
        return book
    base = CUSTOM_BASE_PRESET
    return replace(
        book,
        custom_preset=parse_preset(custom_raw, presets[base], f"{where}.custom"),
        custom_limits=parse_limits(limits_raw, limits[base], f"{where}.custom_limits"),
    )


def _positive(value: object, where: str) -> Decimal:
    """A dollar amount above zero (a zero pot can't trade)."""
    amount = money(value, where)
    if amount == 0:
        raise ConfigError(f"config: {where} must be above 0")
    return amount
