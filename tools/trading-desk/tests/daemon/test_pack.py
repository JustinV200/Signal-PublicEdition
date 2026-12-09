"""build_pack's price facts: news age and moves from code-held prices, "unknown" when missing
(including when the day-stats fetch fails)."""

import asyncio
from datetime import timedelta
from decimal import Decimal as D

import pytest

from trading_desk.agents.context import PriceSummary, render_pack
from trading_desk.agents.review import ReviewedBatch
from trading_desk.agents.triage import TriageResult
from trading_desk.broker import BrokerNetworkError
from trading_desk.daemon.cycles import CycleRequest, run_decision, triage_batch
from trading_desk.watcher import NEWS_HIT, DayStats, Flag, NewsItem


def _news_flag(symbol: str, at, news_price: D | None) -> Flag:
    story = NewsItem("1", f"{symbol} partial approval", (symbol,), "", at)
    return Flag(symbol, NEWS_HIT, f"news 1 tags {symbol}", at, 40, story, news_price)


def _capture_packs(desk) -> list:
    """Swap desk.decide for one that keeps each pack and approves nothing."""
    packs = []

    async def capture(pack, packet_id):
        packs.append(pack)
        return ReviewedBatch((), (), "")

    desk.decide = capture
    return packs


# (stale sources, XYZ last price, its moves since news and since close): the stream's
# last price beats the snapshot's (10.4) unless the stock stream is down.
STREAM_CASES = [
    ((), D("10.5"), (5.0, 16.67)),
    (("stocks_stream",), D("10.4"), (4.0, 15.56)),
]


@pytest.mark.parametrize(("stale", "last", "moves"), STREAM_CASES)
def test_news_flags_get_age_and_moves_with_unknown_fallback(make_desk, stale, last, moves) -> None:
    desk = make_desk()
    packs = _capture_packs(desk)
    desk.prices = {"XYZ": D("10.5")}
    desk.state.stale_sources = stale
    published = desk.clock() - timedelta(minutes=30)
    flags = (_news_flag("XYZ", published, D(10)), _news_flag("ABC", published, None))
    day = DayStats(D(9), D("9.8"), D("10.6"), D("9.7"), D("10.4"))
    request = CycleRequest("escalation", flags, (), {"XYZ": day})
    asyncio.run(run_decision(desk, "aggressive", request))

    (pack,) = packs
    xyz, abc = (flag.news for flag in pack.flags)
    assert (xyz.age_minutes, xyz.price_at_news) == (30, D(10))
    assert (xyz.move_since_news_pct, xyz.move_since_close_pct) == moves
    # No price at publish, no stats, no stream price: every move is unknown, never 0.
    assert (abc.price_at_news, abc.move_since_news_pct, abc.move_since_close_pct) == (None,) * 3
    assert [(p.symbol, p.prev_close, p.last) for p in pack.prices] == [
        ("XYZ", D(9), last),
        ("ABC", None, None),
    ]
    text = render_pack(pack)
    assert '"move_since_news_pct": "unknown"' in text and '"prev_close": "unknown"' in text


class _FailingDayStats:
    def fetch(self, symbols):
        raise BrokerNetworkError("no answer")


def test_failed_day_stats_still_run_the_decision(make_desk) -> None:
    desk = make_desk()
    packs = _capture_packs(desk)
    desk.day_stats = _FailingDayStats()

    async def escalate(flags, held):
        return TriageResult(escalate=True, reasons=("news",))

    desk.triage = escalate
    flag = _news_flag("XYZ", desk.clock(), D(10))
    asyncio.run(triage_batch(desk, (flag,)))
    (pack,) = packs
    assert pack.prices == (PriceSummary("XYZ", None, None, None, None, None),)
