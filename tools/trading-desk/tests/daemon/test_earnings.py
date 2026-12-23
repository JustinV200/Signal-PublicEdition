"""refresh_earnings: fetch slots run once per day (and survive a restart), and the
earnings flags reach the watcher. A fake opener stands in for Finnhub."""

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime

from trading_desk.config import Secret
from trading_desk.daemon.cycles import load_earnings_cache, refresh_earnings
from trading_desk.fundamentals import EarningsState, FinnhubClient

PRE_MARKET = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)  # 07:00 ET, Wednesday
AFTER_OPEN = datetime(2026, 12, 9, 15, 30, tzinfo=UTC)  # 10:30 ET


class Finnhub:
    """Answers AAPL's calendar (reporting Thursday after the close, or with `actual` set,
    reported) and its surprises; counts requests by path."""

    def __init__(self, actual: float | None = None) -> None:
        self.actual = actual
        self.paths: list[str] = []

    def __call__(self, request, timeout: float) -> bytes:
        path = request.full_url.split("/api/v1")[1].split("?")[0]
        self.paths.append(path)
        if path == "/stock/earnings":
            return json.dumps([{"symbol": "AAPL", "period": "2026-09-30", "actual": 1.1}]).encode()
        row = {"symbol": "AAPL", "date": "2026-12-09", "hour": "amc", "epsEstimate": 1.5,
               "epsActual": self.actual}  # fmt: skip
        return json.dumps({"earningsCalendar": [row]}).encode()


def _state(opener: Finnhub) -> EarningsState:
    return EarningsState(FinnhubClient(Secret("k"), opener, lambda _: None, lambda: 0.0))


def _desk(make_desk, opener: Finnhub, now: datetime):
    desk = make_desk()
    stream = replace(desk.settings.stream, watchlist_stocks=("AAPL", "SPY"))
    desk.settings = replace(desk.settings, stream=stream)
    desk.earnings, desk.held, desk.clock = _state(opener), ("AAPL", "BTC/USD"), lambda: now
    return desk


def test_fetch_runs_once_per_slot_and_flags_reach_triage(make_desk):
    opener = Finnhub()
    desk = _desk(make_desk, opener, PRE_MARKET)
    asyncio.run(refresh_earnings(desk))
    asyncio.run(refresh_earnings(desk))
    # One morning round: calendar + surprises for AAPL and SPY; crypto never asked.
    assert sorted(opener.paths) == ["/calendar/earnings"] * 2 + ["/stock/earnings"] * 2
    assert [(f.symbol, f.kind) for f in desk.watcher.drain()] == [("AAPL", "earnings_soon")]

    # A restart reloads the cache and the done slot: no refetch.
    restarted = Finnhub(actual=1.65)
    desk.earnings = _state(restarted)
    asyncio.run(load_earnings_cache(desk))
    asyncio.run(refresh_earnings(desk))
    assert restarted.paths == []
    assert desk.earnings.data.next_report("AAPL", PRE_MARKET.date()) is not None

    # After the open: the calendar only, and the fresh actual raises earnings_reported.
    desk.clock = lambda: AFTER_OPEN
    asyncio.run(refresh_earnings(desk))
    assert restarted.paths == ["/calendar/earnings"] * 2
    flags = [(f.symbol, f.kind) for f in desk.watcher.drain()]
    assert ("AAPL", "earnings_reported") in flags
