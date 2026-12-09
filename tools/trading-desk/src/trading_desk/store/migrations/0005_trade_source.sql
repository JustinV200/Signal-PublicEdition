-- 0005: what started each trade, and the decider's "why not priced in" (spec 7.6, 7.14).
-- trades.source: set by code (agents.review.trade_source) from the decision's trigger and
-- flags: news, big_move, volume_spike, near_stop, near_target, premarket, eod, interrupt
-- or other. Rows from before this migration and adopted trades stay 'unknown'.
-- theses.priced_in: the thesis's reason the edge isn't already in the price ('' for
-- close-only trades and older rows).

ALTER TABLE trades ADD COLUMN source TEXT NOT NULL DEFAULT 'unknown';
ALTER TABLE theses ADD COLUMN priced_in TEXT NOT NULL DEFAULT '';
