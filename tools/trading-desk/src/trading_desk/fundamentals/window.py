"""The earnings window: which stocks report within the next few trading days.

Both the earnings_soon flag and the entry block (agents.execution) use this one rule, so
the decider is warned about exactly the reports that would block it.
"""

from datetime import date, timedelta

from trading_desk.fundamentals.models import EarningsData, EarningsEvent

# A report this many trading days away or nearer (0 = today) is "soon".
EARNINGS_WINDOW_DAYS = 2
SATURDAY = 5


def trading_days_until(today: date, day: date) -> int:
    """Trading days after today up to and including day (0 when day is today or past).

    TODO: market holidays. This counts weekdays only; the daemon's market calendar
    (daemon/market_calendar.py) knows the holidays, but this package can't import the daemon
    and its callers (flags, the entry block) have no calendar to pass, so a holiday still
    stretches the window by a day until one is plumbed through.
    """
    count, current = 0, today
    while current < day:
        current += timedelta(days=1)
        if current.weekday() < SATURDAY:
            count += 1
    return count


def report_soon(data: EarningsData, symbol: str, today: date) -> EarningsEvent | None:
    """symbol's next report if it is within EARNINGS_WINDOW_DAYS trading days, else None."""
    event = data.next_report(symbol, today)
    if event is None or trading_days_until(today, event.day) > EARNINGS_WINDOW_DAYS:
        return None
    return event


def reporting_soon(data: EarningsData, today: date) -> frozenset[str]:
    """Every cached symbol with a report within EARNINGS_WINDOW_DAYS trading days."""
    symbols = {event.symbol for event in data.events}
    return frozenset(s for s in symbols if report_soon(data, s, today) is not None)
