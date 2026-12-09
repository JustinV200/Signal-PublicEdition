"""Risk presets (spec 7.1) and hard risk limits (spec 7.17): the dataclasses, default tables
and the parser that lays config.toml overrides over a base.

Percentages are 0-100 of book equity. Code enforces every value here; no agent can
change them (only config.toml and the console settings, spec 7.17).
"""

from dataclasses import dataclass, fields, replace
from decimal import Decimal
from types import MappingProxyType
from typing import Any

from trading_desk.config.checks import ConfigError, boolean, integer, money, number, reject_unknown

PRESET_NAMES = ("conservative", "balanced", "aggressive")
CUSTOM_PRESET = "custom"
# Instruments a preset may allow. margin/short also need margin_min_equity (Alpaca rule).
INSTRUMENTS = ("stock", "etf", "crypto", "option", "leveraged_etf", "margin", "short")
STYLE_KEYS = ("day", "swing", "long")
PERCENT_MAX = 100.0
# Alpaca allows margin and shorting only at or above this equity (spec section 4).
ALPACA_MARGIN_MIN_EQUITY = Decimal(2000)


@dataclass(frozen=True)
class Preset:
    """One risk preset's trading knobs.

    Attributes:
        max_position_pct: Largest single position, % of book equity.
        instruments: Allowed instruments (subset of INSTRUMENTS).
        style_mix: % of day / swing / long trades; sums to 100 (read-only mapping).
        use_threshold: False means every trade Opus proposes may execute (aggressive).
        min_ev_pct: Minimum expected value, % (only when use_threshold).
        min_probability: Minimum win probability 0-1 (only when use_threshold).
        margin_min_equity: Equity needed before margin/short instruments count as allowed.
    """

    max_position_pct: float
    instruments: frozenset[str]
    style_mix: MappingProxyType[str, int]
    use_threshold: bool
    min_ev_pct: float
    min_probability: float
    margin_min_equity: Decimal = ALPACA_MARGIN_MIN_EQUITY


@dataclass(frozen=True)
class RiskLimits:
    """Hard limits for one preset. Tripping one blocks new entries only (spec 7.17).

    Attributes:
        daily_loss_pct: Loss vs equity at day open that stops new trades until tomorrow.
        drawdown_halt_pct: Loss vs peak equity that halts the book until the owner resumes it.
        max_options_premium_pct: Most options premium held, % of equity.
        max_margin_short_pct: Most margin/short exposure, % of equity.
        max_orders_per_hour: Bug guard against runaway orders.
    """

    daily_loss_pct: float
    drawdown_halt_pct: float
    max_options_premium_pct: float
    max_margin_short_pct: float
    max_orders_per_hour: int


def _style(day: int, swing: int, long: int) -> MappingProxyType[str, int]:
    """A read-only style mix."""
    return MappingProxyType({"day": day, "swing": swing, "long": long})


DEFAULT_PRESETS: MappingProxyType[str, Preset] = MappingProxyType(
    {
        "conservative": Preset(
            max_position_pct=10.0,
            instruments=frozenset({"stock", "etf"}),
            style_mix=_style(day=0, swing=30, long=70),
            use_threshold=True,
            min_ev_pct=2.0,
            min_probability=0.6,
        ),
        "balanced": Preset(
            max_position_pct=25.0,
            instruments=frozenset({"stock", "etf", "crypto"}),
            style_mix=_style(day=20, swing=50, long=30),
            use_threshold=True,
            min_ev_pct=1.0,
            min_probability=0.55,
        ),
        "aggressive": Preset(
            max_position_pct=100.0,
            instruments=frozenset(INSTRUMENTS),
            style_mix=_style(day=50, swing=40, long=10),
            use_threshold=False,
            min_ev_pct=0.0,
            min_probability=0.0,
        ),
    }
)

DEFAULT_LIMITS: MappingProxyType[str, RiskLimits] = MappingProxyType(
    {
        "conservative": RiskLimits(
            daily_loss_pct=3.0,
            drawdown_halt_pct=15.0,
            max_options_premium_pct=0.0,
            max_margin_short_pct=0.0,
            max_orders_per_hour=20,
        ),
        "balanced": RiskLimits(
            daily_loss_pct=5.0,
            drawdown_halt_pct=25.0,
            max_options_premium_pct=0.0,
            max_margin_short_pct=0.0,
            max_orders_per_hour=20,
        ),
        "aggressive": RiskLimits(
            daily_loss_pct=15.0,
            drawdown_halt_pct=50.0,
            max_options_premium_pct=25.0,
            max_margin_short_pct=50.0,
            max_orders_per_hour=30,
        ),
    }
)


def parse_preset(raw: dict[str, Any], base: Preset, where: str) -> Preset:
    """base with raw's keys laid over it, validated.

    Raises:
        ConfigError: Unknown key, unknown instrument, bad style mix or out-of-range value.
    """
    reject_unknown(raw, [field.name for field in fields(Preset)], where)
    changes: dict[str, Any] = {}
    if "max_position_pct" in raw:
        changes["max_position_pct"] = number(
            raw["max_position_pct"], f"{where}.max_position_pct", 0.0, PERCENT_MAX
        )
    if "instruments" in raw:
        changes["instruments"] = _parse_instruments(raw["instruments"], f"{where}.instruments")
    if "style_mix" in raw:
        changes["style_mix"] = _parse_style_mix(raw["style_mix"], f"{where}.style_mix")
    if "use_threshold" in raw:
        changes["use_threshold"] = boolean(raw["use_threshold"], f"{where}.use_threshold")
    if "min_ev_pct" in raw:
        changes["min_ev_pct"] = number(raw["min_ev_pct"], f"{where}.min_ev_pct", 0.0)
    if "min_probability" in raw:
        changes["min_probability"] = number(
            raw["min_probability"], f"{where}.min_probability", 0.0, 1.0
        )
    if "margin_min_equity" in raw:
        changes["margin_min_equity"] = money(
            raw["margin_min_equity"], f"{where}.margin_min_equity", ALPACA_MARGIN_MIN_EQUITY
        )
    return replace(base, **changes)


def parse_limits(raw: dict[str, Any], base: RiskLimits, where: str) -> RiskLimits:
    """base with raw's keys laid over it, validated (percentages 0-100, orders/hour >= 1).

    Raises:
        ConfigError: Unknown key or out-of-range value.
    """
    reject_unknown(raw, [field.name for field in fields(RiskLimits)], where)
    changes: dict[str, Any] = {}
    for key in raw:
        if key == "max_orders_per_hour":
            changes[key] = integer(raw[key], f"{where}.{key}", 1)
        else:
            changes[key] = number(raw[key], f"{where}.{key}", 0.0, PERCENT_MAX)
    return replace(base, **changes)


def _parse_instruments(value: object, where: str) -> frozenset[str]:
    """A list of known instrument names as a frozenset."""
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"config: {where} must be a list of strings, got {value!r}")
    unknown = sorted(set(value) - set(INSTRUMENTS))
    if unknown:
        raise ConfigError(f"config: {where} has unknown instrument(s) {', '.join(unknown)}")
    return frozenset(value)


def _parse_style_mix(value: object, where: str) -> MappingProxyType[str, int]:
    """{day, swing, long} integer percentages summing to 100."""
    if not isinstance(value, dict):
        raise ConfigError(f"config: {where} must be a table, got {value!r}")
    reject_unknown(value, STYLE_KEYS, where)
    mix = {key: integer(value.get(key, 0), f"{where}.{key}", 0) for key in STYLE_KEYS}
    if sum(mix.values()) != PERCENT_MAX:
        raise ConfigError(f"config: {where} must sum to 100, got {sum(mix.values())}")
    return MappingProxyType(mix)
