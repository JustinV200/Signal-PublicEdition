# trading_desk.store

The SQLite database at `.state/desk.db`: connection settings, numbered migrations and the nightly backup.

## Public API

- `open_db(path)`: connect and migrate; what the daemon calls at start.
- `connect(path)`: WAL mode, foreign keys on, `sqlite3.Row` rows. `IN_MEMORY` for a throwaway database.
- `apply_migrations(connection) -> int`, `current_version(connection)`, `latest_version()`.
- `backup_db(db_path, backups_dir, day) -> Path`: `desk-YYYY-MM-DD.db` via SQLite's online backup API.

## Migrations

`migrations/NNNN_name.sql`, numbered from 0001 with no gaps, applied in order, each in one transaction with its `schema_version` row. Never edit one that has shipped; add the next number. 0001 holds the spec section 9 tables except the knowledge graph (`kg_*`, M2). 0002 adds `adopted` to `trades` and `orders_log` (rows the broker's startup reconcile adopted) and `orders_log.est_cost` (TEXT decimal USD). 0003 adds the usage-out marks to `theses` (`usage_out_attempt`, `usage_out_done_at`; spec 7.11). 0004 adds `books.halted` (0/1, the drawdown-halt flag, spec 7.17). 0005 adds `trades.source` (the code-set tag for what started the trade; older rows `unknown`) and `theses.priced_in` (older rows `''`). 0006 adds `order_fills` (Alpaca's `filled_qty` / `filled_avg_price` / time per desk-sent order and bracket leg, keyed by Alpaca order id) and `trades.unfilled` (0/1: an entry that ended with nothing filled). Orders settled before 0006 have no `order_fills` row; `broker.refresh_order_statuses` backfills them by reading each one back once. 0007 adds `research_briefs` (one row per trading day: the researcher's market note and its code-validated ideas as JSON; `agents.research.save_brief` / `load_brief`). 0008 adds the Finnhub earnings cache (`trading_desk.fundamentals`): `earnings_events` (calendar rows per symbol and report date, numbers as decimal strings), `eps_surprises` (past quarters' EPS vs estimate) and `earnings_fetches` (fetch slots done per trading day, so a restart doesn't refetch). 0009 adds `research_briefs.holdings` (the morning reviews of held agent positions, JSON; older rows `[]`) and `research_asks` (one row per question a decider asked mid-decision: book, trading day, packet, symbol, question, `answered`/`unavailable`, findings, source URLs; `agents.research.save_answers`). 0010 adds the readable reasoning to `theses` (`catalyst`, `why`, `risks`, `exit_plan`, `sizing`, the reviewer's `review_note` and `reasoning_by`: `decider`, `summarised` by `trading-desk backfill-reasoning`, or `''` for older rows; all default `''`).

## Money and quantities

Dollar amounts are INTEGER cents (`*_cents` columns) so sums are exact. Quantities and prices are TEXT decimal strings (as Alpaca returns them); read them with `decimal.Decimal`, never float.

## Depends on

The standard library only.
