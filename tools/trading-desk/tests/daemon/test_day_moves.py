"""check_day_moves: the triage timer's day-stats fetch raises day-move flags that reach
triage and the decider's pack."""

import asyncio
from decimal import Decimal as D

from trading_desk.agents.review import ReviewedBatch
from trading_desk.agents.triage import TriageResult
from trading_desk.daemon.cycles import check_day_moves, triage_batch
from trading_desk.watcher import DAY_MOVE, DayStats


class _SlideStats:
    """BTC down 5.5% on the day, ETH down 2%; records what was asked for."""

    def __init__(self) -> None:
        self.asked: list[list[str]] = []

    def fetch(self, symbols):
        self.asked.append(list(symbols))
        return {
            "BTC/USD": DayStats(D(100000), None, None, None, D(94500)),
            "ETH/USD": DayStats(D(4000), None, None, None, D(3920)),
        }


def test_day_move_flags_flow_through_triage_to_the_pack(make_desk) -> None:
    desk = make_desk()
    desk.watcher.set_watchlist(["SPY"], ["BTC/USD", "ETH/USD"])
    stats = desk.day_stats = _SlideStats()
    triaged, packs = [], []

    async def escalate(flags, held):
        triaged.extend(flags)
        return TriageResult(escalate=True, reasons=("btc slide",))

    async def capture(pack, packet_id):
        packs.append(pack)
        return ReviewedBatch((), (), "")

    desk.triage, desk.decide = escalate, capture
    asyncio.run(check_day_moves(desk))
    asyncio.run(triage_batch(desk, desk.watcher.drain()))

    assert "BTC/USD" in stats.asked[0] and "SPY" in stats.asked[0]  # every streamed symbol
    assert [(flag.symbol, flag.kind) for flag in triaged] == [("BTC/USD", DAY_MOVE)]
    (pack,) = packs
    assert ("BTC/USD", DAY_MOVE) in [(line.symbol, line.kind) for line in pack.flags]
