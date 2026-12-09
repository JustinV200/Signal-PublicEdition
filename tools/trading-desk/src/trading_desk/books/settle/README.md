# trading_desk.books.settle

Closes a book's trades and scores their realized P&L from the Alpaca fills stored in `order_fills`. Part of `trading_desk.books`, which re-exports `settle_trades`; the rules are in [../README.md](../README.md) and the `settle.py` docstring.

## Public API

- `settle_trades(db, book_id, now)`: replay the book's fills into each trade's `entry`, `exit`, `pnl_cents`, `unfilled` and `closed`. Idempotent.

## Files

`settle.py` (desk.db reads and writes), `lots.py` (pure lot matching: own trade first for bracket legs, else FIFO per symbol).

## Depends on

`trading_desk.books.cents`, `trading_desk.broker` (`FINAL_ORDER_STATUSES`, `symbol_key`), desk.db migration 0006.
