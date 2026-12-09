"""Day-move flags: a slow move from the previous close flags once per step, per direction,
per day, at the asset class's own threshold."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from trading_desk.config import Signals, Stream
from trading_desk.watcher import DAY_MOVE, DayStats, Watcher

T0 = datetime(2026, 12, 9, 20, 0, tzinfo=UTC)
# Default flag cooldown (900s): it must not drop a new step (regression).
CONFIG = Signals(day_move_pct_stocks=4.0, day_move_pct_crypto=5.0)
TICK = timedelta(seconds=300)  # the triage timer


def _day(prev_close: str, last: str) -> DayStats:
    return DayStats(D(prev_close), None, None, None, D(last))


def _flags(watcher: Watcher, symbol: str, prev_close: str, last: str) -> list[str]:
    watcher.on_day_stats({symbol: _day(prev_close, last)})
    return [flag.detail for flag in watcher.drain() if flag.kind == DAY_MOVE]


def test_slow_crypto_slide_flags_once_per_step_and_resets_on_a_new_day() -> None:
    ticks = iter(range(100))
    watcher = Watcher(Stream(), CONFIG, clock=lambda: T0 + next(ticks) * TICK)
    assert _flags(watcher, "BTC/USD", "100000", "98000") == []  # -2%: under 5%
    (detail,) = _flags(watcher, "BTC/USD", "100000", "94500")  # -5.5%
    assert detail.startswith("-5.50% vs previous close 100000")
    assert _flags(watcher, "BTC/USD", "100000", "94000") == []  # same step: no repeat
    assert len(_flags(watcher, "BTC/USD", "100000", "106000")) == 1  # the other way
    assert len(_flags(watcher, "BTC/USD", "100000", "89000")) == 1  # -11%: step 2
    assert _flags(watcher, "BTC/USD", "100000", "88000") == []
    # A new daily bar: a new reference, so the count starts over.
    assert len(_flags(watcher, "BTC/USD", "94000", "89000")) == 1


@pytest.mark.parametrize(
    ("symbol", "last", "is_flagged"),
    [
        ("AAPL", "95.5", True),  # -4.5%: over the stock threshold
        ("BTC/USD", "95.5", False),  # ...but under crypto's
        ("AAPL", "97", False),
    ],
)
def test_threshold_per_asset_class(symbol: str, last: str, is_flagged: bool) -> None:
    watcher = Watcher(Stream(), CONFIG, clock=lambda: T0)
    assert bool(_flags(watcher, symbol, "100", last)) == is_flagged


def test_unknown_prices_never_flag() -> None:
    watcher = Watcher(Stream(), CONFIG, clock=lambda: T0)
    watcher.on_day_stats({"AAPL": DayStats(None, None, None, None, D(50))})
    watcher.on_day_stats({"MSFT": DayStats(D(100), None, None, None, None)})
    assert watcher.drain() == ()
