"""A book's core (core + satellite): the long-term broad-ETF holdings code keeps topped up.

core_pct of the book value (pot + realized P&L - set-aside, spec 7.1a) is split over
[books.core] weights (symbol -> % of book value); the agents trade only the rest (the
active sleeve). Each preset brings a default core; a custom book starts from
CUSTOM_BASE_PRESET's. core_pct = 0 turns the core off.
"""

import math
from types import MappingProxyType
from typing import Any

from trading_desk.config.checks import ConfigError, number, table

# Most of a pot the core may take: the active sleeve's pot (pot - core) must stay above 0.
MAX_CORE_PCT = 99.0
# Smallest core weight, % of book value (a 0 weight would be a holding that never buys).
MIN_CORE_WEIGHT = 0.01
# Weights are floats (40.5 + 29.5), so their sum is compared with this tolerance.
SUM_TOLERANCE = 1e-9
# Default core per preset: symbol -> % of book value. Broad ETFs Alpaca trades fractionally.
DEFAULT_CORES: MappingProxyType[str, MappingProxyType[str, float]] = MappingProxyType(
    {
        "conservative": MappingProxyType({"VTI": 40.0, "BND": 30.0}),
        "balanced": MappingProxyType({"VTI": 35.0, "QQQ": 15.0}),
        "aggressive": MappingProxyType({"QQQ": 10.0}),
    }
)


def parse_core(
    raw: dict[str, Any], default_preset: str, where: str
) -> tuple[float, MappingProxyType[str, float]]:
    """(core_pct, core) for one [[books]] entry.

    Args:
        raw: The book's table.
        default_preset: Whose DEFAULT_CORES entry applies when neither key is set.
        where: The book's dotted path, for errors.

    Returns:
        The preset's default when neither core_pct nor [books.core] is set; else
        [books.core] (upper-case symbol -> % of book value) with core_pct defaulting to its sum.

    Raises:
        ConfigError: A bad symbol or weight, core_pct out of range, or weights that don't
            sum to core_pct (so core_pct alone, other than 0, is an error).
    """
    if "core_pct" not in raw and "core" not in raw:
        core = DEFAULT_CORES[default_preset]
        return sum(core.values()), core
    core = _weights(table(raw, "core", where), f"{where}.core")
    total = sum(core.values())
    pct = number(raw.get("core_pct", total), f"{where}.core_pct", 0.0, MAX_CORE_PCT)
    if not math.isclose(pct, total, abs_tol=SUM_TOLERANCE):
        raise ConfigError(f"config: {where}.core weights sum to {total} but core_pct is {pct}")
    return pct, core


def _weights(raw: dict[str, Any], where: str) -> MappingProxyType[str, float]:
    """[books.core] as upper-case symbol -> % of book value; crypto pairs can't be core holdings."""
    core: dict[str, float] = {}
    for symbol, weight in raw.items():
        name = symbol.strip().upper()
        if not name or "/" in name or name in core:
            raise ConfigError(f"config: {where} has a bad or repeated symbol {symbol!r}")
        core[name] = number(weight, f"{where}.{symbol}", MIN_CORE_WEIGHT, MAX_CORE_PCT)
    return MappingProxyType(core)
