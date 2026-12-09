"""read_book: a failure while settling trades is logged and the read goes on; trades are
split into today's (opened or closed on the market day) and carried ones, with ET times."""

import logging
from datetime import UTC, datetime

from trading_desk.daemon.cycles import book_view


def test_settle_failure_does_not_stop_the_read(make_broker, monkeypatch, caplog) -> None:
    broker = make_broker("aggressive")

    def broken(*args) -> None:
        raise ValueError("bad stored row")

    monkeypatch.setattr(book_view, "settle_trades", broken)
    with caplog.at_level(logging.ERROR):
        view = book_view.read_book(broker, broker.book_id(), datetime.now(UTC))
    assert view.open_trades == ()
    assert "settling trades" in caplog.text


def test_todays_trades_are_split_from_carried_ones_by_market_day(make_broker) -> None:
    # Regression: the EOD summary called a TSLA buy from the day before one of today's trades.
    broker = make_broker("aggressive")
    db, book_id = broker.db, broker.book_id()
    now = datetime(2026, 12, 9, 21, 15, tzinfo=UTC)  # 16:15 ET on 12-09
    adopted = (
        "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id, opened, "
        "closed, entry, adopted) VALUES (?, ?, 'us_equity', 'buy', '1', ?, ?, ?, '100', 1)"
    )
    # 03:00 UTC on 12-09 is still 12-08 in New York: carried, not today's.
    db.execute(adopted, (book_id, "TSLA", "a1", "2026-12-09T03:00:00+00:00", None))
    # Opened earlier but closed today: one of today's trades.
    db.execute(adopted, (book_id, "AAPL", "a2", "2026-12-07T15:00:00+00:00", now.isoformat()))
    # A desk trade has no `opened`; its entry's first fill time stands in, not the submit
    # time: MSFT is a GTC entry sent 12-08 that filled today; NVDA was sent today but rests.
    desk = (
        "INSERT INTO orders_log (book_id, client_order_id, symbol, side, qty, submitted_at, "
        "status) VALUES (?, ?, ?, 'buy', '2', ?, ?)"
    )
    db.execute(desk, (book_id, "d1", "MSFT", "2026-12-08T15:00:00+00:00", "filled"))
    db.execute(desk, (book_id, "d2", "NVDA", "2026-12-09T15:00:00+00:00", "accepted"))
    fill = (
        "INSERT INTO order_fills (alpaca_order_id, client_order_id, is_leg, status, "
        "filled_qty, event_at) VALUES (?, ?, 0, ?, ?, ?)"
    )
    db.execute(fill, ("x1", "d1", "filled", "2", "2026-12-09T15:00:00.123456789Z"))
    resting = {"id": "x2", "status": "new", "filled_qty": "0", "updated_at": "2026-12-09T15:00:00Z"}
    broker.api.orders["d2"] = resting
    for cid, symbol in (("d1", "MSFT"), ("d2", "NVDA")):
        db.execute(
            "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id) "
            "VALUES (?, ?, 'us_equity', 'buy', '2', ?)",
            (book_id, symbol, cid),
        )
    db.commit()
    view = book_view.read_book(broker, book_id, now)
    opened = {t.symbol: t.opened for t in view.open_trades}
    assert opened == {
        "TSLA": "2026-12-08T22:00:00-05:00",
        "MSFT": "2026-12-09T10:00:00.123456-05:00",
        "NVDA": None,
    }
    assert [t.symbol for t in view.todays_trades] == ["AAPL", "MSFT"]
    assert view.todays_trades[0].closed == "2026-12-09T16:15:00-05:00"
