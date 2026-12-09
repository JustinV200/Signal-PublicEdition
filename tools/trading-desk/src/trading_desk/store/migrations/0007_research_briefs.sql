-- 0007: the once-a-day pre-market research brief (agents.research).
-- research_briefs: one row per New York trading day (day = 'YYYY-MM-DD'), rewritten if the
-- research runs again that day. market_note is the agent's text; ideas is a JSON array of
-- code-validated ideas (symbols on the watchlists, text capped). Everything in it was
-- written by a model that read the web: untrusted, only ever rendered framed.
-- trades.source gains 'research': a trade on a symbol with a research idea that day (see
-- agents.review.trade_source for its precedence).

CREATE TABLE research_briefs (
    day TEXT PRIMARY KEY,
    market_note TEXT NOT NULL,
    ideas TEXT NOT NULL,
    created_at TEXT NOT NULL
);
