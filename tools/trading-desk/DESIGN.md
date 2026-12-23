# trading-desk design: the package contract

The interface contract between the packages in `src/trading_desk/`. Each package is built by its own task against this file and the spec, so names here are exact. Import only from a package's entry point (`from trading_desk.config import load_settings`), never from its internals.

Standalone tool: no imports from other tools. Shared libraries from `packages/` are fine (`signal_untrusted` for untrusted text).

Dependencies point one way: `config` and `store` are the base (they don't import each other); everything later builds on them. Planned packages (spec section 10): `broker/`, `books/`, `rebalance/`, `watcher/`, `sources/`, `agents/`, `council/`, `kg/`, `journal/`, `notify/`, `api/`, `daemon/`. Create each only when it's built.

Tests mirror the source: `tests/<package>/`. Run them from `tools/trading-desk/` with `uv run --frozen pytest`.

## Built: config

`from trading_desk.config import load_settings, Settings, Book, Preset, RiskLimits, PdtRule, Cadences, Notifier, Secret, ConfigError, ...`

- `load_settings(path=None) -> Settings`. `None` reads `tools/trading-desk/config.toml`; a missing file means all defaults and no books. Unknown keys and bad values raise `ConfigError` (a `ValueError`) naming the key.
- `Settings` (frozen): `trading_rpm` (200, from `[trading] rpm`, 1-200, the broker's per-book request budget), `leveraged_etfs` (frozenset of upper-case symbols from `[trading] leveraged_etfs`; default `DEFAULT_LEVERAGED_ETFS`, 28 common 2x/3x and inverse US ETFs such as TQQQ, SQQQ, SOXL, UVXY: the daemon passes it as `DeciderConfig.leveraged_etfs`, so a listed symbol is always flagged and the model can only add more), `context_pack_tokens` (2000, from `[pack] token_cap`), `big_win_threshold_pct` (50, from `[big_win] pct`), `fred_api_key` (Secret), `models: Models`, `pdt: PdtRule`, `cadences: Cadences`, `notifier: Notifier`, `research: Research`, `sources: Mapping[str, bool]`, `stream: Stream`, `signals: Signals`, `presets: Mapping[str, Preset]`, `limits: Mapping[str, RiskLimits]`, `books: tuple[Book, ...]`. `sources`, `presets`, `limits` and `Preset.style_mix` are read-only `MappingProxyType`s of frozen dataclasses, so no code path can change a limit after load (spec 7.17). `preset_for(book)` and `limits_for(book)` return the knobs that apply to a book (a custom book's own).
- `Models` (`[models]`): `triage` ("haiku"), `decider` ("opus"), `reviewer` ("opus"), `research` ("opus", the pre-market web researcher), any SDK alias or full model id; `call_timeout_seconds` (300, min 30). `Settings.secret_values()` lists every configured secret's real value, for log redaction; `mask_secrets(text, secrets)` (config/secret.py) masks them in the daemon log and stored book errors.
- `Preset`: `max_position_pct`, `instruments` (frozenset of `INSTRUMENTS`), `style_mix` ({day, swing, long}), `use_threshold`, `min_ev_pct`, `min_probability`, `margin_min_equity` (Decimal). Defaults: `DEFAULT_PRESETS` (spec 7.1).
- `RiskLimits`: `daily_loss_pct`, `drawdown_halt_pct`, `max_options_premium_pct`, `max_margin_short_pct`, `max_orders_per_hour`. Defaults: `DEFAULT_LIMITS` (spec 7.17). No agent may change these; only config.
- `Book`: `name`, `mode` (paper | live), `key_id`, `secret_key` (Secret), `pot`, `set_aside` (Decimal), `preset` (`PRESET_NAMES` or `CUSTOM_PRESET`), `custom_preset`, `custom_limits`, `core_pct` (float, 0 to 99) and `core` (read-only symbol -> % of book value, summing to `core_pct`; `[[books]] core_pct` / `[books.core]`, else the preset's `DEFAULT_CORES` in `config/core.py`: conservative 70 (VTI 40, BND 30), balanced 50 (VTI 35, QQQ 15), aggressive 10 (QQQ 10), custom = balanced's). `book.core_targets(book_value)`: symbol -> target USD.
- `PdtRule`: `mode` (intraday_margin | legacy_count), `intraday_multiplier_max` (4), `imd_call_days` (2), `imd_freeze_after_days` (5), `imd_freeze_days` (90), `imd_de_minimis_usd` (1000), `imd_de_minimis_pct` (0.05). No day-trade counter.
- `Cadences`: `news_poll_seconds`, `slow_poll_seconds`, `triage_batch_seconds`, `overnight_triage_seconds`, `premarket_time`, `eod_time`.
- `Notifier`: `kind` (none | webhook | rcs), `webhook_url` (Secret), `brief` (bool).
- `Research` (`[research]`): `enabled` (true; also turns on deciders' on-demand research), `time` ("08:30", ET "HH:MM", before `premarket_time`), `timeout_seconds` (1200, min 60: the research call's own cap), `on_demand_timeout_seconds` (300, min 60: each on-demand job's cap).
- `Fundamentals` (`[fundamentals]`): `enabled` (true), `finnhub_key` (Secret, ""; empty turns earnings off, logged once).
- `Stream` (`[stream]`): `max_symbols` (30, 1-30: the free IEX cap), `watchlist_stocks` (SPY, QQQ, IWM, AAPL, MSFT, NVDA, AMZN, TSLA, META, AMD; tickers without "/", at most `max_symbols`; they fill the slots held symbols and agent adds leave), `watchlist_crypto` (BTC/USD, ETH/USD; "BASE/QUOTE" pairs). Both ordered best first, upper-cased, repeats dropped (`checks.symbol_list`). Alpaca most-actives is a `TODO`. `Signals` (`[signals]`): `window_bars` (30, min 3), `momentum_bars` (5, < window_bars), `big_move_pct` (3.0), `day_move_pct_stocks` (4.0), `day_move_pct_crypto` (5.0; both 0.1-100), `volume_spike_multiple` (3.0), `volume_min_move_pct` (0.5), `volume_min_baseline_usd_stocks` (Decimal 100000), `volume_min_baseline_usd_crypto` (Decimal 1000), `volume_open_skip_minutes` (15, 0-390), `near_level_pct` (1.0), `cooldown_seconds` (900). A volume spike flags only when all the volume gates pass (watcher README).
- `Secret`: shows `***` in repr/str/f-strings; `reveal()` gives the value. Call it only where the key is sent.
- Paths: `TOOL_DIR`, `REPO_ROOT`, `DEFAULT_CONFIG_PATH`, `EXAMPLE_CONFIG_PATH`, `STATE_DIR`, `DB_PATH`, `BACKUPS_DIR`, `LOGS_DIR`, `PLANS_DIR`.

**Money:** every dollar value in config is an exact `decimal.Decimal` with at most 2 decimals (TOML floats go through `str()`, so `100.10` is `Decimal("100.10")`). Never use float for money. Percentages and probabilities stay float.

A new key goes in the config code, [config.example.toml](config.example.toml) and this section in the same change; a test checks the example loads to exactly the code defaults.

## Built: store

`from trading_desk.store import open_db, connect, apply_migrations, current_version, latest_version, backup_db, IN_MEMORY`

- `open_db(path) -> sqlite3.Connection`: connect (WAL, foreign keys, `sqlite3.Row`) and migrate. The daemon's one way in.
- `apply_migrations(connection) -> int`: applies `store/migrations/NNNN_name.sql` newer than `schema_version`; each in one transaction. Never edit a shipped migration; add the next number.
- `backup_db(db_path, backups_dir, day) -> Path`: online copy to `desk-YYYY-MM-DD.db`.
- Tables (migration 0001, spec section 9): `books`, `trades` (`client_order_id` UNIQUE: set before sending so a retry reuses it), `theses`, `cadence_overrides`, `alerts`, `orders_log` (`client_order_id` UNIQUE, for the orders/hour cap and dedupe), `equity_marks` (`day_open`/`peak` per book). Migration 0002 adds `adopted` (0/1) to `trades` and `orders_log` for rows reconcile adopted, and `orders_log.est_cost` (TEXT decimal USD, priced in code). Migration 0003 adds the usage-out marks to `theses`; 0004 adds `books.halted` (0/1, the drawdown-halt flag); 0005 adds `trades.source` (the code-set tag for what started the trade: `news`, `big_move`, `volume_spike`, `near_stop`, `near_target`, `premarket` (`day_move` and `research` added later, no migration: the column is free text), `eod`, `interrupt` or `other`; older and adopted rows `unknown`) and `theses.priced_in`; 0006 adds `order_fills` (Alpaca's fill figures per desk-sent order and bracket leg) and `trades.unfilled`; 0007 adds `research_briefs` (one row per ET day: the researcher's market note and validated ideas as JSON); 0008 adds the Finnhub earnings cache (`earnings_events`, `eps_surprises`, `earnings_fetches`); 0009 adds `research_briefs.holdings` and `research_asks`; 0010 adds the readable reasoning columns to `theses` (`catalyst`, `why`, `risks`, `exit_plan`, `sizing`, `review_note`, `reasoning_by`). The `kg_*` tables come in M2.
- **Money in the DB:** dollar amounts are INTEGER cents (`pot_cents`, `set_aside_cents`, `big_win_next_cents`, `pnl_cents`). Quantities and prices (`qty`, `entry`, `exit`, `stop`, `target`) are TEXT decimal strings, read with `Decimal`, since fractional shares and crypto need more than 2 places. `theses.expected_gain_pct` is a REAL estimate, not money.

## Built: guards

`from trading_desk.guards import check_order, OrderIntent, BookState, Decision, Reason, LimitTrip, ALLOW, CLIP, REJECT, pot_cap, DAILY_LOSS, DRAWDOWN, OPTIONS_PREMIUM, MARGIN_SHORT, ORDERS_PER_HOUR`

- `check_order(intent, state, settings) -> Decision`: the broker client calls it for every order and sends only when `decision.is_sendable` (at `new_size` on `CLIP`). Pure; limits come only from `settings` (the book's `preset_for`/`limits_for`).
- `OrderIntent.is_opening` must be derived from Alpaca's positions, and `est_cost` computed in code from a live quote x qty plus fees (at least the notional), never from model output: closing orders skip every entry rule and every money guard trusts the cost. `position_value` is the absolute market value held (Alpaca reports shorts negative). `OrderIntent(book, symbol, asset_class, side, is_opening, est_cost, position_value, is_leveraged_etf, qty=None, notional=None, ev_pct=None, probability=None)`; options and shorts need a whole `qty`. Both inputs raise `ValueError` on float/bool money or any value that could loosen a cap. A close is capped at the quantity held; any excess is a separate opening (`short`) order through `check_order`.
- `BookState` is the pre-send snapshot, every field required (pot/set-aside/realized P&L and `open_cost` = cost basis of open positions + pending entries, from the DB; account fields from Alpaca; no PDT fields).
- `OrderIntent.is_core` (default False; only the core rebalancer sets it): skips the EV/probability threshold and the max-per-position clip; every other rule applies.
- `Decision.trips`: text the owner once per trip; `halt_book`: set the book's halted flag. Rules and boundaries: [guards/README.md](src/trading_desk/guards/README.md).

## Built: agents.runtime

`from trading_desk.agents.runtime import run_agent, AgentRequest, AgentResult, OutputSchema, DecisionLog, detect_usage_out, UsageOut, frame_untrusted, UNTRUSTED_RULE, AgentError, UsageExhausted, AgentTimeout, AgentFailed, BadAgentOutput`

- `run_agent(request, log) -> AgentResult`: one SDK call (isolated CLI: no settings files, no MCP servers, only `allowed_tools`, `autoContinueAtUsageLimit` off), wall-clock timeout, JSON answer checked against `request.schema`, one retry on 5xx/529/`server_error` (never on a timeout). Raises `UsageExhausted` (with `usage.reason`/`usage.resets_at`) the moment the SDK shows usage-out; the usage-out executor (spec 7.11) catches it.
- `DecisionLog(LOGS_DIR, settings.secret_values())`: one `call` record per attempt in `decisions-YYYY-MM.jsonl`; callers append placed orders with `log_orders(call_id, packet_id, orders)`; each on-demand research round is a `log_research(packet_id, record)` record. Secrets are masked before writing.
- Role prompts frame outside text with `frame_untrusted(kind, data, note)`. Details: [agents/runtime/README.md](src/trading_desk/agents/runtime/README.md).

## Built: agents.research

`from trading_desk.agents.research import run_research, ask_research, ResearchInputs, parse_brief, parse_holdings, save_brief, load_brief, save_answers, SPEC, WEB_TOOLS`

- `run_research(inputs, config) -> ResearchBrief`: once per trading day before the pre-market run, one Opus `research` call with `allowed_tools=("WebSearch", "WebFetch")` (the only role with tools; deciders and the day reviewer stay tool-less). `config` is a decider `CallConfig` with `models.research` and `[research] timeout_seconds`.
- `parse_brief` treats the answer as hostile: up to 5 ideas (`symbol, side, thesis, catalyst, why_not_priced_in, entry_note, stop, target, horizon, confidence, sources`), only symbols on the `[stream]` watchlists, malformed ideas dropped, texts capped. `ResearchBrief`/`ResearchIdea` are `agents.context` types; `ContextPack.research` carries today's brief and `render_pack` frames it as `research_ideas`, labelled as untrusted web-read text to verify against prices and flags. A trade on a symbol with an idea today is tagged `research` (`trade_source`: after `day_move`, before `volume_spike`). The brief also reviews each held agent position (`holdings`; each book's pack shows its own) and its market note names the week's major macro releases. On demand, a decider may ask research questions (`ask_research`, one concurrent job per question, rounds until it answers without research; `agents.review` runs them). Details: [agents/research/README.md](src/trading_desk/agents/research/README.md).

## Built: fundamentals

`from trading_desk.fundamentals import build_earnings, EarningsState, fetch_earnings, FinnhubClient, EarningsData, due_slot, reporting_soon, earnings_lines, EarningsFlagger, reported_flags, load_earnings, save_round, slots_done, EARNINGS_WINDOW_DAYS`

- Code-fetched company earnings from Finnhub's free tier (key only in the `X-Finnhub-Token` header, calls paced 1.1 s apart): per stock the earnings calendar (next report date, bmo/amc timing, EPS and revenue estimate/actual) and the last 4 quarters' EPS surprises. Cached in desk.db (migration 0008) with the day's fetch slots (06:00 ET full, 10:00 and 17:00 ET calendar), so a restart doesn't refetch.
- The daemon's `earnings` timer (`cycles.refresh_earnings`) raises `earnings_soon` (held stock reporting within 2 trading days, once per symbol per day) and `earnings_reported` (a cached row gained its actual; detail has the surprise %); packs get framed `earnings` lines; `agents.execution` blocks new agent entries in stocks reporting within 2 trading days unless the order sets `through_earnings: true`. Details: [fundamentals/README.md](src/trading_desk/fundamentals/README.md).

## Built: broker

`from trading_desk.broker import connect_book, BookBroker, QuoteSource, snapshot, BookLedger, AccountSnapshot, place, Proposal, LegOutcome, reconcile, ReconcileReport, Watch, refresh_order_statuses, FINAL_ORDER_STATUSES, BrokerError, BrokerApiError, TokenBucket, RetryPolicy, TradingApi`

- `connect_book(book, settings, db)`: per-book handle; every call shares the book's token bucket at `[trading] rpm` and retries only 429/5xx.
- `snapshot(broker, ledger, *, is_whole_book=False)`: `BookState` from the account plus the DB-side `BookLedger` (equity marks default to the account's `last_equity` for a new book, never 0). By default it's the active sleeve: `open_cost` holds the core reserve (per core symbol max(target, market value)) instead of the core positions' cost basis. `place()` takes the whole book for `Proposal.is_core`. `reconcile` skips core positions.
- `place(broker, proposal, ledger)`: legs from Alpaca's positions (close capped at held, excess opens), each priced in code from a live quote (never the model's cost) and sent through `check_order`; bracket only on opening whole-share regular-hours equity, else `needs_code_watch`; fixed `client_order_id` stored before sending; a retried proposal resumes its recorded legs by id, never re-splits.
- `reconcile(broker)`: adopts orphan positions/orders (`adopted = 1`), returns the positions to watch in code.
- `refresh_order_statuses(broker, book_id)`: before each ledger build; reads the book's unsettled `orders_log` rows back from Alpaca by `client_order_id` (404 -> failed), so filled entries stop counting as pending cost; a filled bracket entry is re-read while an exit leg is live. Every stored answer also upserts `order_fills`. `FINAL_ORDER_STATUSES`: statuses after which an order never changes.
- Also `symbol_key` (crypto-safe symbol compare) and `call_sdk` / `harden_client` (keyless, timeout-bound alpaca-py calls) for other packages that use the SDK. Details: [broker/README.md](src/trading_desk/broker/README.md).

## Built: books

`from trading_desk.books import sync_books, build_ledger, record_marks, set_halted, settle_trades, breached_exits, ExitScan, ExitHit, STOP, TARGET, watch_asset_classes, trading_day, source_stats, SourceStats, idle_days, sleeve_span, first_mark_day, SleeveSpan`

- `sync_books(db, settings) -> dict[str, int]`: at start; inserts missing `books` rows, rewrites `mode`/`pot_cents`/`preset` from config, seeds `set_aside_cents`/`big_win_next_cents` only on insert. Name -> `books.id`.
- `build_ledger(db, book_id, now) -> BookLedger`: fresh before every `snapshot`/`place` (`ledger_for` in execution), after `broker.refresh_order_statuses`. Pending entry cost = `orders_log.est_cost` of opening legs (with a `trades` row) not filled/canceled/rejected/failed/expired; orders in the last hour = non-adopted `orders_log` rows; day-open = today's ET mark or `None`.
- `record_marks(db, book_id, state, now)`: after every snapshot, with the same `now` as its `build_ledger`; stores the day-open mark at the first snapshot of an ET day as max(`state.day_open_equity`, `state.equity`), and a new peak when `state.peak_equity` is above the stored one. `set_halted(db, book_id, is_halted)` on `decision.halt_book`.
- `breached_exits(watches, prices, asset_classes, attempts=None) -> ExitScan` (pure): code-side stop/target for `Watch`es; `hits` each carry a `close_only` `Proposal` (`code-exit-<trade_id>-<attempt>`), `unclassified` lists crossed watches with no known asset class (alert; the other exits still go). The caller removes a watch once its exit is sent (fires once). `watch_asset_classes(db, watches)` gives `asset_classes`. `trading_day(now)`: the ET date. `settle_trades(db, book_id, now)`: after `refresh_order_statuses`, before `build_ledger` (`read_book`); replays `order_fills` into each trade's `closed`, `exit` and `pnl_cents` (closed when its lot is fully exited and its orders are final; partial closes keep realized P&L on the open trade; bracket legs go to their own trade, other exits FIFO per symbol; unfilled entries `unfilled = 1`, closed, no P&L). Idempotent. `source_stats(db)`: per book and `trades.source`, unfilled entries left out, open/closed counts, wins and realized P&L cents (`trading-desk stats`). Details: [books/README.md](src/trading_desk/books/README.md).
- `idle_days(spans, first_day, today, floor, is_trading_day) -> int` (pure): consecutive trading days before today whose held agent trades (`SleeveSpan`: ET open/close day and cost, from `sleeve_span`) cost under `floor`, stopped at `first_mark_day` (the book's first day-open mark) or `IDLE_LOOKBACK_DAYS` (30). Derived from `trades`, no new table; cost basis is compared with today's sleeve value (an approximation).
- Known gaps: when a resumed exit's status is final but not filled (canceled, expired, rejected) the daemon alerts and fires again with attempt + 1 (`daemon.cycles.ExitTracker`); attempts aren't stored in desk.db yet (`TODO` in `exits.py`). A hand-replaced opening leg keeps its `est_cost` reserved (fails safe). A `partially_filled` entry's filled part counts both as pending and in cost basis (conservative). Realized P&L has no fees (`TODO` in `settle.py`); FIFO matching can book an exit to the wrong one of two trades in a symbol; a hand-closed position's trade stays open.

## Built: rebalance

`from trading_desk.rebalance import rebalance_core, plan_core, drift_band, CORE_SOURCE, DRIFT_BAND_PP, MIN_TRADE_USD`

- `rebalance_core(broker, ledger_for, day)`: code-only core upkeep (no model). Whole-book snapshot -> `plan_core` (trim with a close-only market sell or top up with a notional market buy when a holding is more than 5 points of the book value, capped at half its target, off its target; buys within min(pot cap, cash)) -> `broker.place` per order (`is_core`), trades tagged `source = "core"`. `proposal_id` `core-<day>-<symbol>-<side>`: a same-day re-run resumes. The daemon's maintenance tick runs it once per ET day in regular hours (`daemon.cycles.rebalance_cores`; not when paused). Agents can't trade core symbols (`place_approved`, reason `core_symbol`). Details: [rebalance/README.md](src/trading_desk/rebalance/README.md).

## Built: watcher

`from trading_desk.watcher import Watcher, DAY_MOVE, build_feeds, MarketFeeds, Flag, FlagBuffer, Bar, Trade, NewsItem, NewsPoller, SymbolSet, StreamRunner, AlpacaDayStats, DayStats, DayStatsSource, ...`

- `Watcher(settings.stream, settings.signals, clock)`: no I/O. Inputs `on_bar`, `on_trade`, `on_news`; state `set_held(stocks, crypto)`, `set_watchlist(stocks, crypto)`, `set_watches(report.watches)`, `add_symbol(symbol, until) -> reason | None`; outputs `stock_symbols()`, `crypto_symbols()`, `ranked()`, `drain() -> tuple[Flag, ...]` (triage, spec 7.5). A news hit's `Flag.at` is the publish time and `Flag.news_price` the price at or just before it, from the bar window when the flag is raised (`None` if the bars don't reach back).
- `AlpacaDayStats(book, clock).fetch(symbols) -> {symbol: DayStats}` (previous close, today's open/high/low, last; `None` = unknown): one snapshot call per asset class. The daemon fetches the flagged symbols once per escalation (`Desk.day_stats`) for the context pack's price facts, and every streamed symbol once per triage tick (`cycles.check_day_moves` -> `Watcher.on_day_stats`) for day-move flags.
- `build_feeds(settings, watcher, clock) -> MarketFeeds`: one stock (IEX) and one crypto websocket for all books plus the news poll; `await feeds.run(watcher)`; `feeds.stale_sources()` for the context pack. Details: [watcher/README.md](src/trading_desk/watcher/README.md).

## Built: daemon

`from trading_desk.daemon import main, run_daemon, DaemonState, BookStatus, DaemonRunningError`

- `main() -> int`: what `trading-desk run` calls (a failure also prints one stderr line); rotating `LOGS_DIR/daemon.log` with every secret masked, one daemon per `STATE_DIR` (msvcrt on Windows, fcntl on POSIX), runs until Ctrl+C.
- `run_daemon(settings, *, stop_event, state=None)`: start (`open_db`, `sync_books`, `connect_book`, the `[stream]` watchlists into the watcher, per book read + `reconcile`, watcher fed held symbols and watches), then the timers: feeds (restarted on crash), triage (`triage_batch_seconds` in regular hours, else `overnight_triage_seconds`, waits cut at the open/close), pre-market research at `[research] time` (failure-safe: the desk decides without ideas), pre-market/EOD decisions on trading days (weekends skipped; holidays `TODO`; after the EOD runs each book's daily summary is texted once, even for a paused/halted book or a failed cycle), code exits every 5 s (given up after 3 dead orders), maintenance every 60 s (re-read books, exit follow-ups, the daily core rebalance in regular hours, stale sources, usage-out actions, daily `backup_db`).
- `DaemonState` (`books`, `is_usage_out`, `stale_sources`, `set_paused`, `can_trade`) / `BookStatus` (`is_paused`, `is_halted`, `last_cycle`, `last_trigger`, `last_error`): the status the API reads (`daemon/views.py` builds the API's handlers). Pause stops new trades only and isn't stored (a restart unpauses).
- `run_daemon` serves the API (below) on its own loop from just before the first book read; scheduled runs found more than 30 min late (PC asleep) are skipped.
- Gradual deployment of the active sleeve: the shared decider prompt allows a starter position (about a third of the usual size) on a reasonable thesis without a strong catalyst, added to in later tranches while the thesis holds; every gate and limit still applies. A premarket pack carries an idle-cash note (`ContextPack.idle_cash`: idle USD, invested %, idle trading days) when the active sleeve (book value less the core reserve) has had under 25% in positions now and for 3+ trading days before today (`books.idle_days`, closed-market days from the market calendar skipped); it asks for starters or a reason to stay in cash. Constants in `daemon/cycles/pack.py`, not config.
- Per-cycle logic lives in `daemon.cycles` (`Desk`, `run_decision`, `triage_batch`, `agent_call`, `ExitTracker`, ...). Details: [daemon/README.md](src/trading_desk/daemon/README.md).

## Built: api

`from trading_desk.api import serve_api, ApiHandlers, ApiClient, ApiClientError, DaemonNotRunningError, start_server, ApiServer, ApiState, read_state, write_state, LOOPBACK_HOST, STATE_FILE_NAME`

- `serve_api(handlers, state_dir)`: async context manager; `127.0.0.1` on a random port, bearer token in owner-only `STATE_DIR/api.json` (`{port, token, pid}`), removed on stop. Standard library only; never imports the daemon (it takes `ApiHandlers(status, books, set_paused)`).
- Routes: `GET /status`, `GET /books`, `POST /books/<name>/pause|resume`, `POST /pause|resume` (all books). Malformed requests are dropped, a missing/wrong token gets 401, both closed. No go-live route (spec 7.13). Shapes: [api/README.md](src/trading_desk/api/README.md).
- `ApiClient(STATE_DIR)`: `status(timeout_s)`, `books()`, `set_paused(is_paused, book=None)`; `DaemonNotRunningError` when there's no `api.json` or nothing listens.

## Built: cli

`trading-desk run` (foreground `daemon.main()`), `check` (one JSON line `{words, fix, command, config, books, schema_version, db, daemon}`; exit 0 only when the config loads, the migrations apply in memory and the daemon answers `/status`; `daemon` is `up` or `down`), `books` (live from the API, else config-only; never keys), `pause <book>|--all` / `resume <book>|--all` (through the API), `golive <book>` (prints the manual steps, exit 2; never changes a mode), `backfill-reasoning [--apply]` (one-time Haiku summary of older theses; dry run by default), `stats` (per book and source tag: open, closed, win rate, realized P&L total and average; reads desk.db directly and never migrates it). `python -m trading_desk` is the same CLI for the pythonw task. Details: [cli/README.md](src/trading_desk/cli/README.md).
