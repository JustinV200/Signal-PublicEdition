-- 0006: Alpaca's fills per order, so trades can be closed with real realized P&L.
-- order_fills: one row per Alpaca order the desk sent (and each bracket child leg, which
-- has no orders_log row of its own), rewritten from every answer Alpaca gives
-- (broker.record_answer). client_order_id is the desk's orders_log row the order is, or
-- is a bracket leg of. filled_qty/filled_avg_price are TEXT decimals as Alpaca sends them;
-- event_at is Alpaca's filled_at, else its updated_at/submitted_at (fill ordering).
-- books.settle_trades replays these rows into trades.closed/exit/pnl_cents.
-- trades.unfilled: 1 for an entry that ended (canceled, expired, rejected, failed) with
-- nothing filled; it is closed with no P&L and left out of the stats.

CREATE TABLE order_fills (
    alpaca_order_id TEXT PRIMARY KEY,
    client_order_id TEXT NOT NULL,
    is_leg INTEGER NOT NULL CHECK (is_leg IN (0, 1)),
    status TEXT NOT NULL,
    filled_qty TEXT NOT NULL,
    filled_avg_price TEXT,
    event_at TEXT NOT NULL
);
CREATE INDEX order_fills_client_order ON order_fills (client_order_id);

ALTER TABLE trades ADD COLUMN unfilled INTEGER NOT NULL DEFAULT 0 CHECK (unfilled IN (0, 1));
