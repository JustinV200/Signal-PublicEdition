"""earnings_lines: cached earnings data as the context pack's EarningsLines.

A symbol with nothing cached (an ETF, crypto, a stock Finnhub doesn't cover) gets no line,
so the pack stays small.
"""

from collections.abc import Iterable
from dataclasses import replace
from datetime import date

from trading_desk.agents.context import EarningsLine, QuarterEps
from trading_desk.fundamentals.flags import timing_words
from trading_desk.fundamentals.models import EarningsData, surprise_pct
from trading_desk.fundamentals.window import trading_days_until


def earnings_lines(
    data: EarningsData, symbols: Iterable[str], today: date
) -> tuple[EarningsLine, ...]:
    """One line per symbol (in first-seen order, upper-cased) that has any cached data."""
    lines = []
    for symbol in dict.fromkeys(s.upper() for s in symbols):
        line = _line(data, symbol, today)
        if line is not None:
            lines.append(line)
    return tuple(lines)


def _line(data: EarningsData, symbol: str, today: date) -> EarningsLine | None:
    """symbol's line, or None when nothing is cached for it."""
    upcoming, last = data.next_report(symbol, today), data.last_report(symbol)
    quarters = tuple(
        QuarterEps(q.period.isoformat(), q.actual, q.estimate, q.surprise_pct)
        for q in data.quarters(symbol)
    )
    if upcoming is None and last is None and not quarters:
        return None
    line = EarningsLine(
        symbol=symbol,
        next_report=upcoming.day.isoformat() if upcoming else None,
        timing=timing_words(upcoming.hour) if upcoming else None,
        trading_days_until=trading_days_until(today, upcoming.day) if upcoming else None,
        quarters=quarters,
    )
    if last is None:
        return line
    return replace(
        line,
        last_report=last.day.isoformat(),
        revenue_actual=last.revenue_actual,
        revenue_estimate=last.revenue_estimate,
        revenue_surprise_pct=surprise_pct(last.revenue_actual, last.revenue_estimate),
    )
