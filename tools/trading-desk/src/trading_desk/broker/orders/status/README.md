# trading_desk.broker.orders.status

An order's desk.db rows and reading them back from Alpaca. Part of `trading_desk.broker`; other packages use the broker's entry point, never this one.

## Public API

- `record_pending`, `record_answer`, `record_failure`, `recorded_legs`, `client_order_id`, `size_text`, `now_utc`, `NOTIONAL_MARK`, `FAILED`, `FINAL_ORDER_STATUSES`: the `orders_log` / `trades` rows of a leg, written before sending and updated with Alpaca's answer (`records.py`). Every answer also upserts the order's and its bracket legs' fill figures into `order_fills` (`fills.py`; a malformed fill row is skipped with a warning).
- `read_back(broker, cid)`: one order by `client_order_id`, stored; when the answer has no `legs` but stored leg rows exist, each live leg is read by Alpaca id (`leg_reads.py`; 404 -> failed).
- `refresh_order_statuses(broker, book_id) -> int`: `read_back` for every unsettled order of the book, filled bracket entries of open trades with a live leg, and a one-time backfill of final orders with no fill row (`refresh.py`).

## Depends on

`trading_desk.broker` internals (`session.BookBroker`, `fields`, `transport.errors`), desk.db migrations 0001-0006.
