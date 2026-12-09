"""Signals on a symbol's recent minute bars: momentum, volatility, volume spike, rank score.

Pure functions over oldest-first lists. Prices come in as exact Decimal; the signals are
percentages and ratios, so they are floats (DESIGN.md: percentages stay float), except the
dollar baseline, which stays Decimal. Each returns None when there are too few bars.
"""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

PERCENT = 100


@dataclass(frozen=True)
class SymbolSignals:
    """One symbol's signals (None = not enough bars yet).

    Attributes:
        momentum_pct: Close change over the momentum window, in %.
        volatility_pct: Standard deviation of bar-to-bar close returns, in %.
        volume_ratio: Last bar's volume over the mean of the bars before it.
        score: Rank score (see rank_score).
        baseline_usd: Dollars traded per bar before the last one (their mean volume x the
            last close), so a spike over a thin baseline can be told apart.
    """

    momentum_pct: float | None
    volatility_pct: float | None
    volume_ratio: float | None
    score: float
    baseline_usd: Decimal | None


def momentum_pct(closes: Sequence[Decimal], bars: int) -> float | None:
    """% change from the close `bars` bars ago to the last close."""
    if len(closes) <= bars or closes[-bars - 1] <= 0:
        return None
    start = closes[-bars - 1]
    return float((closes[-1] - start) / start * PERCENT)


def volatility_pct(closes: Sequence[Decimal]) -> float | None:
    """Sample standard deviation of close-to-close returns, in % (needs 3+ closes)."""
    returns = [
        float((later - earlier) / earlier)
        for earlier, later in zip(closes, closes[1:], strict=False)
        if earlier > 0
    ]
    if len(returns) < 2:
        return None
    return statistics.stdev(returns) * PERCENT


def _earlier_mean(volumes: Sequence[Decimal]) -> Decimal | None:
    """Mean volume of every bar but the last (needs 2+ earlier bars)."""
    earlier = volumes[:-1]
    if len(earlier) < 2:
        return None
    return sum(earlier, Decimal(0)) / len(earlier)


def volume_ratio(volumes: Sequence[Decimal]) -> float | None:
    """Last volume over the mean of the earlier ones (needs 2+ earlier bars, mean > 0)."""
    mean = _earlier_mean(volumes)
    if mean is None or mean <= 0:
        return None
    return float(volumes[-1] / mean)


def baseline_usd(closes: Sequence[Decimal], volumes: Sequence[Decimal]) -> Decimal | None:
    """Dollars per bar before the last: the earlier mean volume x the last close."""
    mean = _earlier_mean(volumes)
    return None if mean is None or not closes else mean * closes[-1]


def rank_score(momentum: float | None, ratio: float | None) -> float:
    """How interesting a symbol is right now: |momentum %| x volume ratio (at least 1).

    A move on heavy volume ranks above the same move on thin volume; a quiet symbol scores
    0, so the watchlist's own order decides among quiet ones.
    """
    return abs(momentum or 0.0) * max(ratio or 1.0, 1.0)


def compute_signals(
    closes: Sequence[Decimal], volumes: Sequence[Decimal], momentum_bars: int
) -> SymbolSignals:
    """Every signal for one symbol's window (oldest first)."""
    momentum = momentum_pct(closes, momentum_bars)
    ratio = volume_ratio(volumes)
    return SymbolSignals(
        momentum,
        volatility_pct(closes),
        ratio,
        rank_score(momentum, ratio),
        baseline_usd(closes, volumes),
    )
