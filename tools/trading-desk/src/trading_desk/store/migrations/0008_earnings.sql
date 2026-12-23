-- 0008: company earnings from Finnhub (trading_desk.fundamentals), cached so a restart
-- doesn't refetch. Numbers are exact decimal strings (NULL = not given); dates 'YYYY-MM-DD'.
-- earnings_events: Finnhub's earnings calendar, one row per symbol and report date. hour
-- is 'bmo' (before the open), 'amc' (after the close), 'dmh' (during market hours) or ''.
-- eps_actual stays NULL until the company has reported.
-- eps_surprises: the last quarters' EPS actual vs estimate (free tier: last 4 quarters).
-- earnings_fetches: which fetch slots ran on which New York trading day.
-- trades.source gains 'earnings_reported' and 'earnings_soon' (agents.review.trade_source).

CREATE TABLE earnings_events (
    symbol TEXT NOT NULL,
    date TEXT NOT NULL,
    hour TEXT NOT NULL,
    eps_estimate TEXT,
    eps_actual TEXT,
    revenue_estimate TEXT,
    revenue_actual TEXT,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (symbol, date)
);

CREATE TABLE eps_surprises (
    symbol TEXT NOT NULL,
    period TEXT NOT NULL,
    actual TEXT,
    estimate TEXT,
    surprise_pct REAL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (symbol, period)
);

CREATE TABLE earnings_fetches (
    day TEXT NOT NULL,
    slot TEXT NOT NULL,
    done_at TEXT NOT NULL,
    PRIMARY KEY (day, slot)
);
