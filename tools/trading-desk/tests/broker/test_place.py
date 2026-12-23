"""place() against a fake Alpaca: order building, ids on retry, guard rejects, capped closes."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from trading_desk.broker import (
    NOTHING_TO_CLOSE,
    BrokerApiError,
    BrokerNetworkError,
    Proposal,
    Quote,
    place,
)
from trading_desk.guards import REJECT


def _proposal(**changes: object) -> Proposal:
    """A market buy of 10 XYZ (priced at the fake's $10 quote) with a strong thesis."""
    fields = {
        "proposal_id": "run-1#0",
        "symbol": "XYZ",
        "asset_class": "equity",
        "side": "buy",
        "stop": D(9),
        "target": D(12),
        "qty": D(10),
        "ev_pct": 5.0,
        "probability": 0.9,
    }
    return Proposal(**(fields | changes))


def _statuses(broker) -> list[str]:
    return [row[0] for row in broker.db.execute("SELECT status FROM orders_log ORDER BY id")]


# (proposal changes, order_class, time_in_force, needs_code_watch)
BUILD_CASES = [
    ({}, "bracket", "gtc", False),  # whole-share equity, regular hours
    ({"qty": D("2.5")}, None, "day", True),  # fractional
    ({"qty": None, "notional": D(50)}, None, "day", True),
    (
        {"order_type": "limit", "limit_price": D(10), "extended_hours": True},
        None,
        "day",
        True,
    ),
    ({"symbol": "XYZ261218C00010000", "asset_class": "option", "qty": D(1)}, None, "day", True),
    ({"symbol": "BTC/USD", "asset_class": "crypto", "qty": D("0.001")}, None, "gtc", True),
]


@pytest.mark.parametrize(("changes", "order_class", "tif", "is_watched"), BUILD_CASES)
def test_order_body_per_instrument(make_broker, ledger, changes, order_class, tif, is_watched):
    broker = make_broker("aggressive")
    (outcome,) = place(broker, _proposal(**changes), ledger)
    (body,) = broker.api.orders.values()
    assert outcome.is_sent and outcome.needs_code_watch is is_watched
    assert body.get("order_class") == order_class and body["time_in_force"] == tif
    assert isinstance(body.get("qty", body.get("notional")), str)  # exact decimals, no floats
    if order_class == "bracket":
        assert (
            body["stop_loss"] == {"stop_price": "9"} and body["take_profit"]["limit_price"] == "12"
        )


def test_retry_reuses_client_order_id_and_duplicate_is_success(make_broker, ledger):
    broker = make_broker("aggressive")
    # The first POST lands at Alpaca but the answer is a 503; the retry gets "duplicate".
    broker.api.fail_next = [(BrokerApiError(503, None, "unavailable"), True)]
    (first,) = place(broker, _proposal(), ledger)
    (again,) = place(broker, _proposal(), ledger)  # the whole proposal retried later
    assert len(broker.api.orders) == 1
    assert first.is_sent and again.order == first.order
    assert _statuses(broker) == ["accepted"]


def test_retried_close_after_fill_resumes_and_sends_nothing_new(make_broker, make_position, ledger):
    broker = make_broker("aggressive")
    broker.api.positions = [make_position("XYZ", "5")]
    proposal = _proposal(side="sell", qty=D(5), stop=D(12), target=D(9))
    (close,) = place(broker, proposal, ledger)
    broker.api.positions = []  # the close filled
    (resumed,) = place(broker, proposal, ledger)  # a re-split would now send a short
    assert len(broker.api.orders) == 1 and resumed.order == close.order


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (BrokerApiError(403, 40310000, "insufficient buying power"), "failed"),
        (BrokerNetworkError("no answer from Alpaca (ReadTimeout)"), "pending"),  # may have landed
    ],
)
def test_send_error_is_not_retried_and_recorded(make_broker, ledger, error, status):
    broker = make_broker("aggressive")
    broker.api.fail_next = [(error, False)]
    (outcome,) = place(broker, _proposal(), ledger)
    assert not outcome.is_sent and outcome.error
    assert broker.api.orders == {} and broker.api.fail_next == []
    assert _statuses(broker) == [status]


@pytest.mark.parametrize(
    ("changes", "rule"),
    [
        ({"symbol": "XYZ261218C00010000", "asset_class": "option", "qty": D(1)}, "instrument"),
        ({"qty": D(500)}, "max_per_position"),  # 10% of $100 can't buy one $10.05 share
    ],
)
def test_guard_reject_sends_nothing(make_broker, ledger, changes, rule):
    broker = make_broker("conservative")
    broker.api.account |= {"equity": "100", "last_equity": "100"}
    (outcome,) = place(broker, _proposal(**changes), ledger)
    assert outcome.decision.action == REJECT and not outcome.is_sent
    assert rule in {reason.rule for reason in outcome.decision.reasons}
    assert broker.api.orders == {} and _statuses(broker) == []


def test_trading_blocked_account_sends_nothing(make_broker, ledger):
    broker = make_broker("aggressive")
    broker.api.account["trading_blocked"] = True
    (outcome,) = place(broker, _proposal(), ledger)
    assert outcome.error and broker.api.orders == {} and _statuses(broker) == []


CLOSE_CASES = [
    ("aggressive", "XYZ", {}, ["3", "2"]),  # close 3, short the other 2 (bracketed)
    ("conservative", "XYZ", {}, ["3"]),  # conservative can't short
    # Positions may say BTCUSD for an order symbol BTC/USD; crypto can't be shorted.
    ("aggressive", "BTCUSD", {"symbol": "BTC/USD", "asset_class": "crypto"}, ["3"]),
]


@pytest.mark.parametrize(("book", "held_symbol", "changes", "sent_qtys"), CLOSE_CASES)
def test_close_is_capped_and_excess_opens_a_guarded_short(
    make_broker, make_position, ledger, book, held_symbol, changes, sent_qtys
):
    broker = make_broker(book)
    broker.api.positions = [make_position(held_symbol, "3")]
    proposal = _proposal(side="sell", qty=D(5), stop=D(12), target=D(9), **changes)
    outcomes = place(broker, proposal, ledger)
    bodies = list(broker.api.orders.values())
    assert [body["qty"] for body in bodies] == sent_qtys
    assert "order_class" not in bodies[0]  # the capped close: plain sell of what's held
    if len(sent_qtys) == 2:
        assert bodies[1]["side"] == "sell" and bodies[1]["order_class"] == "bracket"
    else:
        assert outcomes[1].decision.action == REJECT
    trades = broker.db.execute("SELECT side, qty FROM trades").fetchall()
    assert [tuple(row) for row in trades] == ([("sell", "2")] if len(sent_qtys) == 2 else [])


@pytest.mark.parametrize(
    ("position", "sent_qtys"),
    [
        (("3", "long"), ["3"]),  # the excess 2 is dropped, never a short
        (("3", "short"), []),  # held the other way: nothing to close
        (None, []),  # nothing held
    ],
)
def test_close_only_never_opens_a_position(make_broker, make_position, ledger, position, sent_qtys):
    broker = make_broker("aggressive")
    if position:
        broker.api.positions = [make_position("XYZ", position[0], side=position[1])]
    proposal = _proposal(side="sell", qty=D(5), stop=D(12), target=D(9), close_only=True)
    outcomes = place(broker, proposal, ledger)
    assert [body["qty"] for body in broker.api.orders.values()] == sent_qtys
    assert broker.db.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0
    if not sent_qtys:
        assert [outcome.error for outcome in outcomes] == [NOTHING_TO_CLOSE]


@pytest.mark.parametrize(("quote", "is_sent"), [((D(9), D(10)), True), ((D(1999), D(2000)), False)])
def test_cost_is_priced_from_the_quote_not_the_model(make_broker, ledger, quote, is_sent):
    broker = make_broker("aggressive")
    broker.quotes.quotes["XYZ"] = Quote(*quote, datetime.now(UTC))
    (outcome,) = place(broker, _proposal(), ledger)
    # 10 x $2000 ask is over the $10k pot cap however cheap the decider thought it was.
    assert outcome.is_sent is is_sent
    if not is_sent:
        assert outcome.decision.action == REJECT and broker.api.orders == {}
    else:
        cost = broker.db.execute("SELECT est_cost FROM orders_log").fetchone()[0]
        assert D(cost) == D("100.500")  # 10 x $10 ask + 0.5% buffer


@pytest.mark.parametrize(
    ("bid", "ask", "age"),
    [(D(0), D(10), timedelta(0)), (D(10), D(0), timedelta(0)), (D(9), D(10), timedelta(minutes=6))],
)
def test_one_sided_or_stale_quote_sends_nothing(make_broker, ledger, bid, ask, age):
    broker = make_broker("aggressive")
    broker.quotes.quotes["XYZ"] = Quote(bid, ask, datetime.now(UTC) - age)
    (outcome,) = place(broker, _proposal(), ledger)
    assert "quote" in outcome.error and broker.api.orders == {}


# (symbol, asset_class, notional, limit, time_in_force)
NOTIONAL_LIMIT_CASES = [
    ("XYZ", "equity", D(15), D("258.50"), "day"),
    ("ETH/USD", "crypto", D(20), D(3000), "gtc"),
]


@pytest.mark.parametrize(
    ("symbol", "asset_class", "notional", "limit", "tif"), NOTIONAL_LIMIT_CASES
)
def test_notional_limit_is_sent_as_fractional_qty(
    make_broker, ledger, symbol, asset_class, notional, limit, tif
):
    broker = make_broker("aggressive")
    proposal = _proposal(
        symbol=symbol,
        asset_class=asset_class,
        qty=None,
        notional=notional,
        order_type="limit",
        limit_price=limit,
    )
    (outcome,) = place(broker, proposal, ledger)
    (body,) = broker.api.orders.values()
    expected = (notional / limit).quantize(D("0.000000001"), rounding="ROUND_DOWN")
    assert outcome.is_sent
    assert body["qty"] == format(expected, "f") and "notional" not in body
    assert body["type"] == "limit" and body["limit_price"] == format(limit, "f")
    assert body["time_in_force"] == tif and "order_class" not in body


def test_notional_limit_sell_sends_nothing(make_broker, make_position, ledger):
    broker = make_broker("aggressive")
    broker.api.positions = [make_position("XYZ", "5")]
    proposal = _proposal(
        side="sell", qty=None, notional=D(15), order_type="limit", limit_price=D(100)
    )
    (outcome,) = place(broker, proposal, ledger)
    assert not outcome.is_sent and outcome.error and not broker.api.orders
