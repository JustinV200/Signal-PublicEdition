"""The API's /books view: a position carries its trade's stop, target and usage-out action."""

import asyncio

from trading_desk.daemon.cycles import CycleRequest, run_decision
from trading_desk.daemon.views import api_handlers


def test_books_view_joins_positions_to_their_theses(make_desk, make_position):
    desk = make_desk([["XYZ"]])  # the decider buys 10 XYZ: stop 9, target 12, sell
    asyncio.run(run_decision(desk, "aggressive", CycleRequest("premarket")))
    broker = desk.brokers["aggressive"]
    broker.api.positions = [make_position("XYZ", "10"), make_position("HAND", "1")]
    broker.api.account["equity"] = "10050"

    (book,) = asyncio.run(api_handlers(desk).books())["books"]
    assert (book["mode"], book["pnl"], book["pnl_pct"]) == ("PAPER", "50.00", "0.50")
    held, by_hand = book["positions"]
    assert (held["stop"], held["target"], held["usage_out"]) == ("9", "12", "sell")
    assert by_hand["stop"] is None
    # A position with a thesis carries its readable reasoning (old-style trade: rationale only).
    assert (held["reason_line"], held["reasoning_by"], held["rationale"]) == (
        "Why: test",
        "decider",
        "test",
    )
    assert isinstance(held["trade_source"], str)
    assert "reason_line" not in by_hand
