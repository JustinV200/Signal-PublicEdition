"""rebalance_core against the fake Alpaca: building the core, the drift band, the cash
room, and that reconcile and usage-out leave core holdings alone."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal as D
from types import MappingProxyType

import pytest

from trading_desk.agents.decider import parse_trades
from trading_desk.agents.execution import place_approved
from trading_desk.agents.execution.journal import pending_sells
from trading_desk.agents.runtime import DecisionLog
from trading_desk.books import build_ledger
from trading_desk.broker import NOTHING_TO_CLOSE, managed_core, reconcile
from trading_desk.rebalance import rebalance_core

DAY = date(2026, 12, 9)
CORE = MappingProxyType({"VTI": 40.0, "BND": 30.0})


@pytest.fixture
def core_broker(make_broker):
    """The conservative test book ($10k pot, 10% max per position) with a 70% core."""
    broker = make_broker("conservative")
    broker.book = replace(broker.book, core_pct=70.0, core=CORE)
    return broker


def _run(broker):
    now = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)
    return rebalance_core(broker, lambda: build_ledger(broker.db, broker.book_id(), now), DAY)


def _sent(broker) -> list[tuple]:
    return [
        (o["symbol"], o["side"], o.get("notional"), o.get("qty"), o.get("order_class"))
        for o in broker.api.orders.values()
    ]


def _fill_after_answer(broker, make_position) -> None:
    """Alpaca answers each order "accepted", then it fills at $100 and becomes a position
    (a market order a moment later), as only a status read-back shows."""
    submit = broker.api.submit_order

    def submit_then_fill(body):
        order = submit(body)
        answer = dict(order)
        qty = str(D(body["notional"]) / 100)
        order |= {"status": "filled", "filled_qty": qty, "filled_avg_price": "100"}
        broker.api.positions.append(make_position(body["symbol"], qty, "100"))
        return answer

    broker.api.submit_order = submit_then_fill


def test_first_run_builds_the_core_once_and_core_is_left_alone(core_broker, make_position):
    _fill_after_answer(core_broker, make_position)
    _run(core_broker)
    # Notional buys to target: not clipped to conservative's 10% per position, no bracket.
    # BND fits only because the filled VTI buy no longer counts as pending too.
    expected = [("VTI", "buy", "4000.00", None, None), ("BND", "buy", "3000.00", None, None)]
    assert _sent(core_broker) == expected
    sources = core_broker.db.execute("SELECT DISTINCT source FROM trades").fetchall()
    assert [row[0] for row in sources] == ["core"]
    # A retry the same day sends nothing more (on target now; same-day ids resume).
    _run(core_broker)
    assert len(core_broker.api.orders) == 2
    # Once held: no orphan adoption, no code watches, nothing for usage-out to sell.
    report = reconcile(core_broker)
    assert report.adopted_positions == () and report.watches == ()
    assert pending_sells(core_broker.db, core_broker.book_id()) == []


# (VTI shares held at $100, account changes, orders sent). BND is always at its $3000 target.
DRIFT_CASES = [
    ("44", {}, []),  # $4400: within 5 points of the pot ($500) of the $4000 target
    ("46", {}, [("VTI", "sell", None, "6.000000000", None)]),  # $600 over: trim
    ("34", {}, [("VTI", "buy", "600.00", None, None)]),  # $600 under: top up
    # $600 under but only $300 cash: cut so cost + 0.5% buffer fits (300 / 1.005).
    ("34", {"non_marginable_buying_power": "300"}, [("VTI", "buy", "298.50", None, None)]),
]


@pytest.mark.parametrize(("vti_shares", "account", "expected"), DRIFT_CASES)
def test_drift_band_and_cash_room(core_broker, make_position, vti_shares, account, expected):
    core_broker.api.account |= account
    core_broker.api.positions = [
        make_position("VTI", vti_shares, "100"),
        make_position("BND", "30", "100"),
    ]
    _run(core_broker)
    assert _sent(core_broker) == expected


def _item(side: str, qty: int, stop: str, target: str) -> dict:
    """A decider trade in VTI with a thesis, as the model writes it."""
    thesis = {
        "expected_gain_pct": 5, "stop": stop, "target": target, "probability": 0.7,
        "horizon": "2 days", "rationale": "r", "usage_out": "sell", "priced_in": "p",
    }  # fmt: skip
    return {"symbol": "VTI", "asset_class": "equity", "side": side, "qty": qty, "thesis": thesis}


def test_agent_trade_in_a_core_symbol_stays_the_agents(
    core_broker, make_position, ledger, tmp_path
):
    # An agent's VTI trade from before the core was turned on.
    core_broker.db.execute(
        "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id, source) "
        "VALUES (?, 'VTI', 'equity', 'buy', '50', 'agent-vti', 'news')",
        (core_broker.book_id(),),
    )
    core_broker.api.positions = [make_position("VTI", "50", "100")]
    _run(core_broker)
    # VTI isn't core yet: no trim of the agent's $5000; BND is built.
    assert _sent(core_broker) == [("BND", "buy", "3000.00", None, None)]
    assert [w.symbol for w in reconcile(core_broker).watches] == ["VTI"]
    # The agent may close its own trade (sent close-only), but never open more.
    trades, _ = parse_trades([_item("sell", 50, "110", "80"), _item("buy", 5, "90", "120")], "c1")
    report = place_approved(core_broker, trades, lambda: ledger, DecisionLog(tmp_path, []), "p")
    (_, (closed,)), (_, (refused,)) = report.results
    assert closed.is_sent and closed.order["side"] == "sell" and closed.order["qty"] == "50"
    # Close-only: a buy with no short to cover opens nothing.
    assert not refused.is_sent and refused.error == NOTHING_TO_CLOSE


def test_core_buy_cut_off_mid_send_stays_core(core_broker):
    # The VTI buy lands at Alpaca, then the desk dies before anything after the send runs.
    submit = core_broker.api.submit_order

    def land_then_die(body):
        # Already tagged core as it goes out (a crash here would leave no later chance).
        sources = core_broker.db.execute("SELECT source FROM trades").fetchall()
        assert [row[0] for row in sources] == ["core"]
        submit(body)
        raise RuntimeError("daemon killed")

    core_broker.api.submit_order = land_then_die
    with pytest.raises(RuntimeError):
        _run(core_broker)
    assert managed_core(core_broker.db, core_broker.book_id(), CORE) == {"VTI", "BND"}
    # The next run resumes VTI (no second send) and builds BND.
    core_broker.api.submit_order = submit
    _run(core_broker)
    assert [o[0] for o in _sent(core_broker)] == ["VTI", "BND"]


def test_symbol_dropped_from_core_is_sold_and_stays_code_managed(
    core_broker, make_position, ledger, tmp_path
):
    # BND was core (an open core trade) but the config now holds only VTI.
    core_broker.book = replace(
        core_broker.book, core_pct=40.0, core=MappingProxyType({"VTI": 40.0})
    )
    core_broker.db.execute(
        "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id, source) "
        "VALUES (?, 'BND', 'equity', 'buy', '30', 'core-bnd', 'core')",
        (core_broker.book_id(),),
    )
    core_broker.api.positions = [
        make_position("VTI", "40", "100"),
        make_position("BND", "30", "100"),
    ]
    _run(core_broker)
    assert _sent(core_broker) == [("BND", "sell", None, "30.000000000", None)]
    # Until it's sold it's still the core's: no agent trade in it, no watch.
    trades, _ = parse_trades([_item("buy", 5, "90", "120") | {"symbol": "BND"}], "c1")
    report = place_approved(core_broker, trades, lambda: ledger, DecisionLog(tmp_path, []), "p")
    ((_, (refused,)),) = report.results
    assert [r.rule for r in refused.decision.reasons] == ["core_symbol"]
    assert reconcile(core_broker).watches == ()


def test_halted_book_trims_but_never_buys(core_broker, make_position):
    core_broker.db.execute("UPDATE books SET halted = 1")
    core_broker.api.positions = [make_position("VTI", "46", "100")]  # over; BND empty
    results = _run(core_broker)
    assert _sent(core_broker) == [("VTI", "sell", None, "6.000000000", None)]
    (_, (bnd_buy,)) = results[1]
    assert "halted" in {reason.rule for reason in bnd_buy.decision.reasons}
