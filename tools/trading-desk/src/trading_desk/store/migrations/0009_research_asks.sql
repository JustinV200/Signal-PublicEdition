-- 0009: on-demand research and the morning held-position reviews (agents.research).
-- research_briefs.holdings: a JSON array of the morning researcher's code-validated reviews
-- of held agent (sleeve) positions; '[]' for briefs stored before this migration.
-- research_asks: one row per question a decider asked mid-decision. status is 'answered'
-- or 'unavailable' (the job failed or timed out); findings and sources (a JSON array of
-- URLs) are '' / '[]' then. Everything a researcher wrote read the web: untrusted, only
-- ever rendered framed. day is the New York trading day ('YYYY-MM-DD').

ALTER TABLE research_briefs ADD COLUMN holdings TEXT NOT NULL DEFAULT '[]';

CREATE TABLE research_asks (
    id INTEGER PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES books(id),
    day TEXT NOT NULL,
    packet_id TEXT NOT NULL,
    symbol TEXT,
    question TEXT NOT NULL,
    status TEXT NOT NULL,
    findings TEXT NOT NULL,
    sources TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX research_asks_book_day ON research_asks (book_id, day);
