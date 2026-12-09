-- 0001: the desk's core tables (spec section 9).
-- Dollar amounts are INTEGER cents (*_cents) so sums are exact; never store money as REAL.
-- Quantities and prices are TEXT decimal strings (as Alpaca returns them): fractional shares
-- and crypto need more than 2 places, so read them with decimal.Decimal, never float.
-- Times are ISO-8601 UTC text; JSON columns hold JSON text.
-- TODO: kg_nodes, kg_edges and the kg_fts FTS5 table come with the knowledge graph in M2
-- (spec 7.8); add them as the next numbered migration.

CREATE TABLE books (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    mode TEXT NOT NULL CHECK (mode IN ('paper', 'live')),
    -- Which configured Alpaca account the book trades (never the keys themselves).
    account_ref TEXT NOT NULL DEFAULT '',
    pot_cents INTEGER NOT NULL CHECK (pot_cents > 0),
    set_aside_cents INTEGER NOT NULL DEFAULT 0 CHECK (set_aside_cents >= 0),
    preset TEXT NOT NULL,
    custom_knobs TEXT NOT NULL DEFAULT '{}',
    -- Equity at which the next big-win text fires (re-arms each +50%, spec 7.12).
    big_win_next_cents INTEGER
);

CREATE TABLE trades (
    id INTEGER PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES books(id),
    symbol TEXT NOT NULL,
    instrument TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    qty TEXT NOT NULL,
    -- Set before the order is sent, so a retry after a crash reuses it and Alpaca
    -- refuses the duplicate (spec section 14).
    client_order_id TEXT NOT NULL UNIQUE,
    alpaca_order_ids TEXT NOT NULL DEFAULT '[]',
    opened TEXT,
    closed TEXT,
    entry TEXT,
    exit TEXT,
    -- Realized P&L after fees, once closed.
    pnl_cents INTEGER
);
CREATE INDEX trades_book_open ON trades (book_id, closed);

CREATE TABLE theses (
    trade_id INTEGER PRIMARY KEY REFERENCES trades(id),
    -- The decider's estimate, % of the position (an estimate, not money).
    expected_gain_pct REAL NOT NULL,
    -- Prices, TEXT decimals like entry/exit.
    stop TEXT NOT NULL,
    target TEXT NOT NULL,
    probability REAL NOT NULL CHECK (probability BETWEEN 0 AND 1),
    horizon TEXT NOT NULL,
    rationale TEXT NOT NULL,
    usage_out_action TEXT NOT NULL CHECK (usage_out_action IN ('sell', 'hold')),
    outcome_score REAL
);

CREATE TABLE cadence_overrides (
    id INTEGER PRIMARY KEY,
    -- A source name or a ticker.
    target TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL CHECK (interval_seconds > 0),
    until TEXT NOT NULL
);

CREATE TABLE alerts (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}'
);

-- Every order sent, for the max-orders-per-hour limit (spec 7.17) and duplicate refusal.
CREATE TABLE orders_log (
    id INTEGER PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES books(id),
    client_order_id TEXT NOT NULL UNIQUE,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    qty TEXT NOT NULL,
    submitted_at TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE INDEX orders_log_book_time ON orders_log (book_id, submitted_at);

-- Equity snapshots the loss limits compare against: the day's opening equity and the peak.
CREATE TABLE equity_marks (
    id INTEGER PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES books(id),
    ts TEXT NOT NULL,
    -- Integer cents like every money column.
    equity_cents INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('day_open', 'peak'))
);
CREATE INDEX equity_marks_book_kind ON equity_marks (book_id, kind, ts);
