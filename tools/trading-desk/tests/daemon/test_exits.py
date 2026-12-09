"""Code exits: an unsent exit waits for the next re-arm; a crossed stop fires once; a dead
exit retries at attempt + 1 until it is given up."""

from datetime import UTC, datetime
from decimal import Decimal as D

from trading_desk.broker import Quote, Watch, client_order_id
from trading_desk.daemon.cycles import ExitTracker

BELOW_STOP = {"XYZ": D("8.5")}


def test_exit_lifecycle_unsent_fired_dead_given_up(make_desk, make_position):
    desk = make_desk()
    broker = desk.brokers["aggressive"]
    broker.api.positions = [make_position("XYZ", "10")]
    trade_id = broker.db.execute(
        "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id) "
        "VALUES (?, 'XYZ', 'equity', 'buy', '10', 'entry-1')",
        (desk.book_ids["aggressive"],),
    ).lastrowid
    tracker, ledger_for = ExitTracker("aggressive"), desk.ledger_for("aggressive")
    watch = Watch("XYZ", D(10), trade_id, D(9), D(12), False)
    tracker.arm([watch])

    # A stale quote: nothing sent, and not retried every exit check, only on the next arm.
    broker.quotes.quotes["XYZ"] = Quote(D(10), D(10), datetime(2020, 1, 1, tzinfo=UTC))
    unsent = tracker.check(broker, BELOW_STOP, ledger_for)
    assert [n.key[0] for n in unsent] == ["exit-error"]
    assert (tracker.armed, broker.api.orders) == ({}, {})
    del broker.quotes.quotes["XYZ"]
    tracker.arm([watch])  # the maintenance refresh

    first = tracker.check(broker, BELOW_STOP, ledger_for)
    assert tracker.check(broker, BELOW_STOP, ledger_for) == []  # fired once
    assert [n.key[0] for n in first] == ["exit-sent"]

    # (dead attempt, its follow-up texts): two retries, then the trade is given up.
    for attempt, texts in [(0, ["exit-sent", "exit-dead"]), (1, ["exit-sent", "exit-dead"]),
                           (2, ["exit-sent", "exit-gave-up"])]:  # fmt: skip
        cid = client_order_id("aggressive", f"code-exit-{trade_id}-{attempt}", "close")
        broker.api.orders[cid]["status"] = "canceled"
        assert [n.key[0] for n in tracker.follow_up(broker, ledger_for)] == texts
        tracker.check(broker, BELOW_STOP, ledger_for)
    assert len(broker.api.orders) == 3
    tracker.arm([watch])  # a refresh doesn't bring a given-up exit back
    assert tracker.armed == {}
