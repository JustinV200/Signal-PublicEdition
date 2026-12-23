"""EarningsLine and QuarterEps: a symbol's earnings facts as the context pack holds them.

The daemon fills these from trading_desk.fundamentals (Finnhub, fetched by code). The
numbers are third-party data, so render_pack frames them as untrusted like other outside
data. None means Finnhub didn't give it; the pack shows "unknown".
"""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class QuarterEps:
    """One past quarter's EPS against the estimate (period = fiscal quarter end, ISO)."""

    period: str
    actual: Decimal | None
    estimate: Decimal | None
    surprise_pct: float | None


@dataclass(frozen=True)
class EarningsLine:
    """One symbol's earnings facts.

    Attributes:
        symbol: The ticker.
        next_report: The next report's date (ISO), None if none is scheduled.
        timing: "before open", "after close", "during market" or "unknown".
        trading_days_until: Trading days from today to the report (0 = today).
        last_report: The latest report's date on the calendar (ISO), if known.
        revenue_actual, revenue_estimate, revenue_surprise_pct: That report's revenue.
        quarters: The last few quarters' EPS, newest first.
    """

    symbol: str
    next_report: str | None
    timing: str | None
    trading_days_until: int | None
    last_report: str | None = None
    revenue_actual: Decimal | None = None
    revenue_estimate: Decimal | None = None
    revenue_surprise_pct: float | None = None
    quarters: tuple[QuarterEps, ...] = ()
