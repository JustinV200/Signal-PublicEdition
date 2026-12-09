"""record_marks: the day-open mark once per ET day, the peak only ever rising."""

from datetime import UTC, datetime
from decimal import Decimal as D

from trading_desk.books import build_ledger, record_marks
from trading_desk.broker import snapshot

# 03:00 UTC on 12-08 is still 12-07 in New York; 15:00 UTC on 12-08 is the next ET day.
DAY_ONE = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
DAY_ONE_LATE = datetime(2026, 12, 8, 3, 0, tzinfo=UTC)
DAY_TWO = datetime(2026, 12, 8, 15, 0, tzinfo=UTC)


def _mark(broker, now, equity, last_equity):
    """Take a snapshot at the given account values and record its marks; the ledger after."""
    broker.api.account |= {"equity": equity, "last_equity": last_equity}
    state = snapshot(broker, build_ledger(broker.db, broker.book_id(), now)).state
    record_marks(broker.db, broker.book_id(), state, now)
    ledger = build_ledger(broker.db, broker.book_id(), now)
    return ledger.day_open_equity, ledger.peak_equity


def test_marks_persist_across_days(make_broker):
    broker = make_broker("aggressive")
    # First snapshot: day-open is the higher of yesterday's close and current equity.
    assert _mark(broker, DAY_ONE, "900", "950") == (D(950), D(950))
    # Same ET day: day-open stays, a new high raises the peak, a dip never lowers it.
    assert _mark(broker, DAY_ONE, "1100", "950") == (D(950), D(1100))
    assert _mark(broker, DAY_ONE_LATE, "1050", "950") == (D(950), D(1100))
    # New ET day: no mark yet. Equity above last_equity (after-hours crypto gains) is
    # the day-open, so those gains can't become loss room; then it sticks.
    assert build_ledger(broker.db, broker.book_id(), DAY_TWO).day_open_equity is None
    assert _mark(broker, DAY_TWO, "1200", "1050") == (D(1200), D(1200))
    assert _mark(broker, DAY_TWO, "990", "1000") == (D(1200), D(1200))
