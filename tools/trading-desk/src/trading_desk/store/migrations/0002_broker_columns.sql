-- 0002: columns the broker needs (spec section 14).
-- adopted: a position or open order found at Alpaca on startup reconcile with no desk
-- record; stored with adopted = 1 and no thesis, so it shows up as unplanned.
-- est_cost: the order's cost as priced in code when it was sent (TEXT decimal USD, fees
-- and slippage included), so pending opening orders can count against the pot cap.

ALTER TABLE trades ADD COLUMN adopted INTEGER NOT NULL DEFAULT 0 CHECK (adopted IN (0, 1));
ALTER TABLE orders_log ADD COLUMN adopted INTEGER NOT NULL DEFAULT 0 CHECK (adopted IN (0, 1));
ALTER TABLE orders_log ADD COLUMN est_cost TEXT;
