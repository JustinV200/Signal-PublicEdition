-- 0003: usage-out bookkeeping on theses (spec 7.11: each action fires once).
-- usage_out_attempt: which close order is current. The close's proposal id is
-- "usage-out-<trade_id>-<attempt>", so a re-run after a crash resumes the same order by
-- client_order_id; it is bumped only when that order ended canceled, expired or rejected
-- at Alpaca, so the next close gets a fresh id (Alpaca keeps the dead one's id taken).
-- usage_out_done_at: set once the close filled or nothing of the trade is held any more;
-- the trade is then never touched again (trades.closed is set with it).

ALTER TABLE theses ADD COLUMN usage_out_attempt INTEGER NOT NULL DEFAULT 0;
ALTER TABLE theses ADD COLUMN usage_out_done_at TEXT;
