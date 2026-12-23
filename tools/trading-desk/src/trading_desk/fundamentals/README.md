# trading_desk.fundamentals

Company earnings from Finnhub's free tier, fetched by code (no model): each stock's next report date and timing, and its last 4 quarters' EPS against the estimate. The daemon feeds it to the decider packs, raises `earnings_soon` / `earnings_reported` flags, and blocks new agent entries before a report (`agents.execution`).

## Public API

- `build_earnings(config) -> EarningsState | None`: from `[fundamentals]` (`enabled`, `finnhub_key`). `None`, logged once, when off or the key is empty; the desk runs without earnings. `EarningsState` (`client`, `data`, `flagger`, `retry_at`, `is_disabled`) is what the daemon keeps.
- `FinnhubClient(key, opener=urllib, sleep, monotonic).get(path, params)`: the key goes only in the `X-Finnhub-Token` header, never a URL. Calls are spaced 1.1 s apart (free tier: 60 a minute). Errors: `FinnhubAuthError` (401: stop until restart), `FinnhubRateLimited` (429: stop the round), `FinnhubUnreachable` (network error or timeout: stop the round, so a dead server doesn't cost a timeout per call), `FinnhubError` (anything else: other HTTP codes such as 403 for a resource the plan lacks, bad JSON: skip that symbol). Messages never hold the key.
- `fetch_earnings(client, symbols, today, with_surprises) -> FetchResult` (`window`, `events` per symbol, `surprises`, `failed`): per stock, `/calendar/earnings` with `symbol`, `from` = today - 7 days, `to` = today + 90 (free tier: 1 month of history plus new updates), and with `with_surprises` `/stock/earnings` (free tier: the last 4 quarters, EPS only). `stock_symbols` drops crypto pairs before any call and maps an OCC option symbol to its underlying (deduped); ETFs answer with nothing. A symbol whose call fails is skipped; auth, rate-limit and network errors stop the round.
- Parsing (`parse.py`): every row checked (a missing date or period, a bool or string number: that row is skipped), numbers as exact `Decimal`s via `str`, malformed rows skipped and counted, rows for another symbol ignored. The surprise % is recomputed from actual and estimate, not taken from Finnhub.
- `EarningsData` (`events`, `surprises`; `next_report(symbol, today)`: first unreported report on or after today; `last_report(symbol)`; `quarters(symbol)`: last 4, newest first), `EarningsEvent` (`symbol`, `day`, `hour` bmo/amc/dmh/"", EPS and revenue estimate/actual), `EpsSurprise`.
- `load_earnings(db, today)`, `save_round(db, result, day, slots)` (replaces each symbol's events in the fetched window, upserts surprises, marks the slots done, returns the reloaded cache), `slots_done(db, day)`: desk.db migration 0008, worker thread only.
- `due_slot(et_time, done) -> (slot, covered) | None`, `MORNING`: the day's fetch slots, New York time: `morning` 06:00 (calendar and surprises, before the 09:00 pre-market run; always first, whenever the desk starts that day), `after_open` 10:00 and `after_close` 17:00 (calendar only, to catch the actuals). Only the latest passed slot runs after a late start; it marks the earlier ones done too.
- `EARNINGS_WINDOW_DAYS` (2), `reporting_soon(data, today)`: stocks whose next report is within 2 trading days (0 = today). Trading days are weekdays (`TODO` in `window.py`: market holidays).
- `EarningsFlagger().soon(data, held, today, at)`: `earnings_soon` for held stocks in the window, once per symbol per New York day (in memory: a restart may raise today's again). `reported_flags(old, new, held, at)`: `earnings_reported` for a cached row that had no actual EPS and now has one; detail `reported <day> <timing>: EPS a vs est e (+s%), revenue ...`. A row seen for the first time never flags, so the first fetch doesn't flood triage.
- `earnings_lines(data, symbols, today) -> tuple[EarningsLine, ...]`: the context pack's lines (`agents.context`), one per symbol with any data.

## Fails open

The entry block and the flags only know what is cached: a stock never fetched (not on the watchlist, held, streamed or in the research brief when its slot ran), a stock whose call failed, and anything before the day's first successful fetch (no key, Finnhub down, the first run before 06:00 ET) are treated as having no report coming, so entries in them are not blocked.

## Files

`models.py`, `finnhub.py` (client, errors), `parse.py`, `fetch.py`, `store.py`, `slots.py`, `window.py`, `flags.py`, `lines.py`, `state.py`.

## Not verified yet

- Against the live API with a real key: field names and free-tier coverage are from Finnhub's published API schema (swagger, 2026-12-09), not a live call. `/stock/metric` (P/E, margins) was left out: its metric key names couldn't be confirmed from the docs.

## Depends on

`trading_desk.config` (`Fundamentals`, `Secret`, `CRYPTO_SEPARATOR`), `trading_desk.watcher` (`Flag`, the earnings kinds, `priority_for`), `trading_desk.agents.context` (`EarningsLine`, `QuarterEps`), the standard library (`urllib`).
