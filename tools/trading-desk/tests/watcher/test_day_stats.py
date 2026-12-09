"""day_stats: an Alpaca snapshot as the day's numbers; today's bar told from the last session's."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from trading_desk.watcher import AlpacaDayStats, DayStats
from trading_desk.watcher.day_stats import day_stats

NOW = datetime(2026, 12, 8, 15, 0, tzinfo=UTC)


def _bar(started: datetime, close: float) -> SimpleNamespace:
    return SimpleNamespace(timestamp=started, open=10.1, high=10.9, low=9.8, close=close)


@pytest.mark.parametrize(
    ("daily_started", "expected"),
    [
        # In the session: previous close from the bar before, the day from today's bar.
        (
            NOW - timedelta(hours=10),
            DayStats(*map(Decimal, ("9.5", "10.1", "10.9", "9.8", "10.4"))),
        ),
        # Pre-market: the latest daily bar is the last session's, so it is the previous
        # close and today's open/high/low are unknown.
        (NOW - timedelta(hours=34), DayStats(Decimal("10.2"), None, None, None, Decimal("10.4"))),
    ],
)
def test_snapshot_gives_previous_close_and_the_day(daily_started, expected) -> None:
    snapshot = SimpleNamespace(
        daily_bar=_bar(daily_started, 10.2),
        previous_daily_bar=_bar(daily_started - timedelta(days=1), 9.5),
        latest_trade=SimpleNamespace(price=10.4),
    )
    assert day_stats(snapshot, NOW) == expected


class _SnapshotClient:
    """Stands in for an alpaca-py data client: records each snapshot request."""

    def __init__(self) -> None:
        self.requested: list[list[str]] = []

    def _snapshots(self, request) -> dict:
        symbols = list(request.symbol_or_symbols)
        self.requested.append(symbols)
        trade = SimpleNamespace(price=1.5)
        return {s: SimpleNamespace(daily_bar=None, previous_daily_bar=None, latest_trade=trade)
                for s in symbols}  # fmt: skip

    get_stock_snapshot = _snapshots
    get_crypto_snapshot = _snapshots


def test_fetch_makes_one_call_per_asset_class_and_merges() -> None:
    # Built without __init__: no keys or real clients needed.
    source = AlpacaDayStats.__new__(AlpacaDayStats)
    source._stocks, source._crypto = _SnapshotClient(), _SnapshotClient()
    source._clock = lambda: NOW
    stats = source.fetch(["AAPL", "BTC/USD", "TSLA"])
    assert source._stocks.requested == [["AAPL", "TSLA"]]
    assert source._crypto.requested == [["BTC/USD"]]
    assert set(stats) == {"AAPL", "BTC/USD", "TSLA"}
    assert stats["BTC/USD"].last == Decimal("1.5")
