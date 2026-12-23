"""place_approved and run_usage_out against the fake Alpaca from tests/conftest.py."""

import json
from dataclasses import replace
from decimal import Overflow
from types import MappingProxyType

import pytest

import trading_desk.agents.execution.placement as placement_module
import trading_desk.agents.execution.usage_out as usage_out_module
from trading_desk.agents.decider import parse_trades
from trading_desk.agents.execution import place_approved, run_usage_out
from trading_desk.agents.runtime import DecisionLog
from trading_desk.broker import BrokerApiError, BrokerNetworkError, place

REAL_PLACE = place


def _open_two_trades(broker, ledger, trade_item, log: DecisionLog):
    """Place XYZ (usage-out sell) and ABC (usage-out hold), 10 shares each (bracketed)."""
    hold = trade_item(symbol="ABC")
    hold["thesis"] = hold["thesis"] | {"usage_out": "hold"}
    first = trade_item()
    first["thesis"] = first["thesis"] | {"catalyst": "Q3 beat (10-27)"}
    trades, _ = parse_trades([first, hold], "c1")
    tagged = tuple(replace(trade, source="news", review_note="fine") for trade in trades)
    return place_approved(broker, tagged, lambda: ledger, log, "pkt-1")


def _bug_on_abc(broker, proposal, ledger):
    if proposal.symbol == "ABC":
        raise Overflow("a number too big for the context")
    return REAL_PLACE(broker, proposal, ledger)


@pytest.mark.parametrize(
    ("failure", "statuses", "thesis_symbols"),
    [
        (None, ["accepted", "accepted"], ["XYZ", "ABC"]),
        # XYZ's answer is lost: its trades row still gets the thesis.
        ("answer_lost", ["not_sent", "accepted"], ["XYZ", "ABC"]),
        # A bug while placing ABC is reported and doesn't skip logging XYZ.
        ("bug_on_second", ["accepted", "not_sent"], ["XYZ"]),
    ],
)
def test_placement_stores_thesis_and_logs_orders(
    make_broker, ledger, trade_item, tmp_path, monkeypatch, failure, statuses, thesis_symbols
):
    broker = make_broker("aggressive")
    if failure == "answer_lost":
        broker.api.fail_next = [(BrokerNetworkError("read timed out"), True)]
    if failure == "bug_on_second":
        monkeypatch.setattr(placement_module, "place", _bug_on_abc)
    report = _open_two_trades(broker, ledger, trade_item, DecisionLog(tmp_path, []))
    rows = broker.db.execute(
        "SELECT t.symbol, t.source, h.usage_out_action, h.stop, h.target, h.priced_in, "
        "h.catalyst, h.review_note, h.reasoning_by "
        "FROM theses h JOIN trades t ON t.id = h.trade_id ORDER BY t.id"
    ).fetchall()
    expected = {"XYZ": "sell", "ABC": "hold"}
    priced_in = "move since the news is +0.3% of a +20% target"
    catalyst = {"XYZ": "Q3 beat (10-27)", "ABC": ""}
    assert [tuple(r) for r in rows] == [
        (
            symbol,
            "news",
            expected[symbol],
            "9",
            "12",
            priced_in,
            catalyst[symbol],
            "fine",
            "decider",
        )
        for symbol in thesis_symbols
    ]
    (line,) = "".join(f.read_text() for f in tmp_path.glob("decisions-*.jsonl")).splitlines()
    record = json.loads(line)
    assert (record["kind"], record["call_id"], record["packet_id"]) == ("orders", "c1", "pkt-1")
    assert [(o["symbol"], o["status"]) for o in record["orders"]] == list(
        zip(["XYZ", "ABC"], statuses, strict=True)
    )
    assert len(report.errors) == (failure == "bug_on_second")
    assert report.trips == () and not report.halt_book


def _crash_after_send(broker, proposal, ledger):
    REAL_PLACE(broker, proposal, ledger)
    raise RuntimeError("daemon killed after the close was sent")


@pytest.mark.parametrize("side", ["buy", "sell"])
def test_agents_cannot_trade_core_symbols(
    make_broker, make_position, ledger, trade_item, tmp_path, side
):
    broker = make_broker("aggressive")
    broker.book = replace(broker.book, core_pct=10.0, core=MappingProxyType({"QQQ": 10.0}))
    broker.api.positions = [make_position("QQQ", "10")]
    thesis = trade_item()["thesis"] | {"stop": "11", "target": 8} if side == "sell" else None
    item = trade_item(symbol="qqq", side=side, **({"thesis": thesis} if thesis else {}))
    trades, _ = parse_trades([item], "c1")
    report = place_approved(broker, trades, lambda: ledger, DecisionLog(tmp_path, []), "pkt")
    ((_, (outcome,)),) = report.results
    assert [r.rule for r in outcome.decision.reasons] == ["core_symbol"]
    assert broker.api.orders == {}


@pytest.mark.parametrize(
    ("changes", "held", "sent_sides", "rules"),
    [
        ({}, None, [], ["earnings_soon"]),  # a new entry is blocked
        ({"qty": None, "notional": 500}, None, [], ["earnings_soon"]),  # dollar entry too
        ({"through_earnings": True}, None, ["buy"], []),  # acknowledged: it goes
        ({"side": "sell"}, "10", ["sell"], []),  # closing a held position always goes
        ({"side": "sell"}, None, [], ["earnings_soon"]),  # a short entry is blocked
        # An option on a reporting stock is blocked too.
        (
            {"symbol": "XYZ261218C00010000", "asset_class": "option", "qty": 1},
            None,
            [],
            ["earnings_soon"],
        ),
    ],
)
def test_entries_are_blocked_before_earnings(
    make_broker, make_position, ledger, trade_item, tmp_path, changes, held, sent_sides, rules
):
    broker = make_broker("aggressive")
    if held:
        broker.api.positions = [make_position("XYZ", held)]
    item = trade_item(**changes)
    if changes.get("side") == "sell":
        item["thesis"] = item["thesis"] | {"stop": "11", "target": 8}
    trades, _ = parse_trades([item], "c1")
    report = place_approved(
        broker, trades, lambda: ledger, DecisionLog(tmp_path, []), "pkt", frozenset({"XYZ"})
    )
    ((_, outcomes),) = report.results
    reasons = [r.rule for o in outcomes if o.decision for r in o.decision.reasons]
    assert [r for r in reasons if r == "earnings_soon"] == rules
    assert [o["side"] for o in broker.api.orders.values()] == sent_sides


def _closes(broker) -> list[dict]:
    """The usage-out closes sent: simple sell orders."""
    return [o for o in broker.api.orders.values() if o["side"] == "sell"]


@pytest.mark.parametrize(
    ("failure", "xyz_held", "closes"),
    [
        (None, "10", ["10"]),
        ("answer_lost", "10", ["10"]),
        ("crash_after_send", "10", ["10"]),
        ("held_less", "4", ["4"]),  # capped at what the account holds
        ("close_expired", "10", ["10", "10"]),  # a dead close is replaced, once
        # The replacement comes back rejected: reported, and replaced on the next run.
        ("close_rejected", "10", ["10", "10", "10"]),
        # The entry never filled: it's canceled, and the 10 XYZ held (not this trade's)
        # are left alone.
        ("entry_unfilled", "10", []),
        # The entry fills while its cancel is in flight: the close is sized from the trade's
        # own fills, late one included.
        ("entry_fills_while_canceling", "10", ["10"]),
    ],
)
def test_usage_out_closes_each_sell_trade_exactly_once(
    make_broker, make_position, ledger, trade_item, tmp_path, monkeypatch, failure, xyz_held, closes
):
    broker = make_broker("aggressive")
    _open_two_trades(broker, ledger, trade_item, DecisionLog(tmp_path, []))
    entries = {o["symbol"]: o for o in broker.api.orders.values()}
    for symbol, entry in entries.items():
        if symbol == "ABC" or failure not in ("entry_unfilled", "entry_fills_while_canceling"):
            broker.api.fill(entry["client_order_id"])
    abc = make_position("ABC", "10")
    broker.api.positions = [make_position("XYZ", xyz_held), abc]
    # XYZ's open orders go pending_cancel: no close in that run nor in the next one
    # (422 on the re-cancel), and the unfilled entry isn't marked done yet.
    for _ in range(2):
        (action,) = run_usage_out(broker, lambda: ledger)
        assert action.error and not action.is_done
    assert _closes(broker) == []
    if failure == "entry_fills_while_canceling":
        broker.api.fill(entries["XYZ"]["client_order_id"])  # fills while pending_cancel
    broker.api.tick()
    if failure == "answer_lost":
        broker.api.fail_next = [(BrokerNetworkError("read timed out"), True)]
    if failure == "crash_after_send":
        monkeypatch.setattr(usage_out_module, "place", _crash_after_send)
        with pytest.raises(RuntimeError):
            run_usage_out(broker, lambda: ledger)
        monkeypatch.undo()
    for run in range(3):  # usage runs out again and again
        actions = run_usage_out(broker, lambda: ledger)
        broker.api.tick()
        if failure in ("close_expired", "close_rejected") and run == 0:
            _closes(broker)[0]["status"] = "expired"
            broker.api.submit_status = "rejected" if failure == "close_rejected" else "accepted"
        if failure == "close_rejected" and run == 1:
            assert "rejected" in actions[0].error
            broker.api.submit_status = "accepted"
    assert [o["qty"] for o in _closes(broker)] == closes  # ABC (hold): none
    # Only XYZ's open orders (bracket legs, or the unfilled entry) were canceled.
    xyz_ids = {o["id"] for o in (entries["XYZ"], *entries["XYZ"]["legs"])}
    assert broker.api.canceled and set(broker.api.canceled) <= xyz_ids
    # The close fills: the trade is done and closed for good.
    for close in _closes(broker):
        if close["status"] == "accepted":
            broker.api.fill(close["client_order_id"])
    broker.api.positions = [abc]
    run_usage_out(broker, lambda: ledger)
    assert run_usage_out(broker, lambda: ledger) == ()
    closed = broker.db.execute("SELECT symbol FROM trades WHERE closed IS NOT NULL").fetchall()
    assert [row[0] for row in closed] == ["XYZ"]


def test_refused_close_then_position_gone_sends_nothing(
    make_broker, make_position, ledger, trade_item, tmp_path
):
    broker = make_broker("aggressive")
    _open_two_trades(broker, ledger, trade_item, DecisionLog(tmp_path, []))
    for entry in list(broker.api.orders.values()):
        broker.api.fill(entry["client_order_id"])
    broker.api.positions = [make_position("XYZ", "10")]
    run_usage_out(broker, lambda: ledger)  # cancels XYZ's bracket legs
    broker.api.tick()
    broker.api.fail_next = [(BrokerApiError(403, 40310000, "insufficient qty available"), False)]
    (action,) = run_usage_out(broker, lambda: ledger)
    assert action.error and not action.is_sent
    broker.api.positions = []  # e.g. closed by hand meanwhile
    sent_before = len(broker.api.orders)
    (action,) = run_usage_out(broker, lambda: ledger)
    assert action.is_done and len(broker.api.orders) == sent_before  # nothing sent
    assert run_usage_out(broker, lambda: ledger) == ()
