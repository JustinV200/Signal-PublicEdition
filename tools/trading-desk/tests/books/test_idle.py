"""idle_days: consecutive idle trading days before today, closed-market days skipped, the
count stopped by a held day, the desk's first day or the look-back window."""

from datetime import date
from decimal import Decimal as D

import pytest

from trading_desk.books import SleeveSpan, idle_days

TODAY = date(2026, 12, 3)  # a Thursday, the week after Thanksgiving (Thu 11-26)
FLOOR = D(250)
THANKSGIVING = date(2026, 11, 26)


def _is_trading_day(day: date) -> bool:
    return day.weekday() < 5 and day != THANKSGIVING


CASES = [
    # Idle since 11-23: 11-23..25, 11-27, 11-30..12-02 (holiday and weekend skipped).
    ((), date(2026, 11, 23), 7),
    # A trade held 11-27..11-30 at the floor stops the count at Monday: Tue and Wed.
    ((SleeveSpan(date(2026, 11, 27), date(2026, 11, 30), D(250)),), date(2026, 11, 1), 2),
    # Held but under the floor counts as idle; the window starts at the first mark.
    ((SleeveSpan(date(2026, 11, 30), None, D(100)),), date(2026, 12, 1), 2),
    # A trade still open since before the window: never idle.
    ((SleeveSpan(date(2026, 10, 1), None, D(900)),), date(2026, 10, 1), 0),
    # No marks yet: the desk never read the book, so nothing is known to be idle.
    ((), None, 0),
    # Stopped at the 30-day window (from 11-03): 21 trading days, Thanksgiving skipped.
    ((), date(2026, 1, 1), 21),
]


@pytest.mark.parametrize(("spans", "first_day", "expected"), CASES)
def test_idle_days_counts_back_over_trading_days(spans, first_day, expected) -> None:
    assert idle_days(spans, first_day, TODAY, FLOOR, _is_trading_day) == expected
