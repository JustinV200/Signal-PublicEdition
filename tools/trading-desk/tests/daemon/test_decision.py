"""One decision cycle on the fake Alpaca: placing and texting, limit trips, halt, pause."""

import asyncio
from datetime import UTC, datetime

import pytest

from trading_desk.agents.runtime import AgentError
from trading_desk.broker import BrokerApiError
from trading_desk.daemon.cycles import CycleRequest, run_cycle_safely, run_decision
from trading_desk.daemon.scheduled import summary_safely

PREMARKET = CycleRequest("premarket")


def _run_cycles(desk, count: int) -> None:
    async def run() -> None:
        for _ in range(count):
            await run_decision(desk, "aggressive", PREMARKET)

    asyncio.run(run())


def test_cycle_places_approved_trade(make_desk):
    # Its text: tests/daemon/test_activity.py.
    desk = make_desk([["XYZ"]])
    _run_cycles(desk, 1)
    (order,) = desk.brokers["aggressive"].api.orders.values()
    assert (order["symbol"], order["side"], order["qty"]) == ("XYZ", "buy", "10")
    assert desk.state.books["aggressive"].last_trigger == "premarket"


def _fill_order_cap(db, book_id: int) -> None:
    """30 orders in the last hour: the aggressive book's orders-per-hour limit."""
    now = datetime.now(UTC).isoformat()
    db.executemany(
        "INSERT INTO orders_log (book_id, client_order_id, symbol, side, qty, submitted_at, "
        "status) VALUES (?, ?, 'ABC', 'buy', '1', ?, 'filled')",
        [(book_id, f"old-{n}", now) for n in range(30)],
    )


def _drawdown(db, book_id: int) -> None:
    """A peak of $20k against $10k equity: the aggressive book's 50% drawdown halt."""
    db.execute(
        "INSERT INTO equity_marks (book_id, ts, equity_cents, kind) VALUES (?, ?, ?, 'peak')",
        (book_id, datetime.now(UTC).isoformat(), 2_000_000),
    )


def _pause(desk) -> None:
    desk.state.set_paused(True, "aggressive")


@pytest.mark.parametrize(
    ("setup", "decider_calls", "trip_texts", "is_halted"),
    [
        # The cap trips on both cycles but is texted once; nothing is sent.
        ("order_cap", 2, 1, False),
        # The drawdown halt is stored, so the second cycle doesn't run.
        ("drawdown", 1, 1, True),
        ("paused", 0, 0, False),
        # Paused while the decider runs: its approved trade is dropped, the next cycle skipped.
        ("paused_mid_cycle", 1, 0, False),
    ],
)
def test_cycle_trips_halt_and_pause(make_desk, setup, decider_calls, trip_texts, is_halted):
    desk = make_desk([["XYZ"], ["XYZ"]])
    db, book_id = desk.brokers["aggressive"].db, desk.book_ids["aggressive"]
    if setup == "order_cap":
        _fill_order_cap(db, book_id)
    elif setup == "drawdown":
        _drawdown(db, book_id)
    elif setup == "paused":
        _pause(desk)
    scripted = desk.decide
    if setup == "paused_mid_cycle":

        async def pausing_decide(pack, packet_id):
            _pause(desk)
            return await scripted(pack, packet_id)

        desk.decide = pausing_decide
    _run_cycles(desk, 2)
    assert scripted.calls == decider_calls
    assert not desk.brokers["aggressive"].api.orders
    assert sum("Limit tripped" in text for text in desk.notifier.texts) == trip_texts
    # The decision text names the guard that blocked the trade.
    blocked = any("XYZ at market blocked by" in text for text in desk.notifier.texts)
    assert blocked == bool(trip_texts)
    stored = db.execute("SELECT halted FROM books WHERE id = ?", (book_id,)).fetchone()[0]
    assert (bool(stored), desk.state.books["aggressive"].is_halted) == (is_halted, is_halted)


def _failing_account(error: Exception):
    """A get_account stand-in that raises error."""

    def get_account():
        raise error

    return get_account


@pytest.mark.parametrize(
    ("setup", "expected"),
    [
        ("trade", ": 1 trades"),  # the order the cycle sent
        ("agent_error", ": 0 trades"),  # the decider failed; the summary still goes
        ("drawdown", "(halted): 0 trades"),
        ("read_error", "aggressive daily summary unavailable: BrokerApiError"),
    ],
)
def test_eod_daily_summary_goes_once_per_day_whatever_the_cycle_did(
    make_desk, fake_keys, setup, expected
):
    script = [AgentError("decider timed out")] if setup == "agent_error" else [["XYZ"]]
    desk = make_desk(script)
    if setup == "drawdown":
        _drawdown(desk.brokers["aggressive"].db, desk.book_ids["aggressive"])
    if setup == "read_error":
        # An error message holding the secret: the text must carry it masked.
        error = BrokerApiError(401, None, f"bad key {fake_keys[1]}")
        desk.brokers["aggressive"].api.get_account = _failing_account(error)

    async def run() -> None:
        await run_cycle_safely(desk, "aggressive", CycleRequest("eod"))
        for _ in range(2):
            # The schedule timer's path: a summary error is logged and kept, not raised.
            await summary_safely(desk, "aggressive", desk.clock())

    asyncio.run(run())
    (summary,) = [text for text in desk.notifier.texts if "daily summary" in text.lower()]
    assert expected in summary
    assert all(key not in summary for key in fake_keys)
