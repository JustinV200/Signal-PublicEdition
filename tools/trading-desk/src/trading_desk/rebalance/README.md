# trading_desk.rebalance

Code-only upkeep of each book's long-term core (core + satellite). A book's `core_pct` of its book value (pot + realized P&L - set-aside) sits in broad ETFs (`Book.core`, symbol -> % of book value; preset defaults in `config/core.py`); the agents trade only the rest, the active sleeve. No model is ever called here.

## Public API

- `rebalance_core(broker, ledger_for, day) -> tuple[(Proposal, tuple[LegOutcome, ...]), ...]`: one whole-book snapshot (`broker.snapshot(..., is_whole_book=True)`), `plan_core`, then each order through `broker.place` (guards, fixed `client_order_id`, `orders_log`/`trades` rows) with a fresh ledger per order, built after `broker.refresh_order_statuses` so a buy that already filled counts once (as a position, not also as pending); the opened trade is written with `trades.source = "core"` before the send (`broker.place` for `is_core`), so a crash mid-send never leaves an untagged core trade. Only code-managed symbols are traded (`broker.managed_core`: the configured core plus symbols still held under an open core trade, less any with an open agent trade). A symbol dropped from the config (preset or weights changed) but still under an open core trade gets target 0 and is sold in full with a close-only market sell; until then it stays code-managed (agents can't trade it, no reconcile watch, shown in the pack's core section with target 0). Nothing with no core or a trading-blocked account. A `BrokerError` propagates (retry later).
- `plan_core(targets, account, day) -> tuple[Proposal, ...]` (pure): per core symbol, value = Alpaca's market value vs target = book value (pot + realized P&L - set-aside, spec 7.1a) x weight. Outside the drift band (`drift_band(target, book_value)`: `DRIFT_BAND_PP` = 5 points of the book value, at most half the target so a small weight still builds, at least `MIN_TRADE_USD` = $1) it trims with a close-only market sell (qty = excess / the position's price, 9 places) or buys the shortfall with a notional market order (whole cents). Buys share one room, `min(pot_cap, non_marginable_buying_power)` of the whole book (never margin), each cut so its cost plus the broker's 0.5% buffer fits. Trims first. A symbol with an open order is skipped; a short in a core symbol is left alone. `proposal_id` = `core-<ET day>-<symbol>-<side>`, so a re-run the same day resumes the order already sent instead of doubling it.
- `CORE_SOURCE` (defined in `broker`), `DRIFT_BAND_PP`, `MIN_TRADE_USD`.

## Guards on core orders

Core proposals set `is_core`, carried into `OrderIntent.is_core`. They pass every `check_order` rule except two: the preset's EV/probability threshold and the max-per-position clip (their size is the configured weight, e.g. VTI 40% on a 10%-per-position conservative book). They still face the pot cap (whole book), buying power and cash-only rules, instruments, the halted flag, daily loss, drawdown, orders per hour and the exposure limits. So a halted or loss-limited book gets no core buys, while its trims (closing orders) still go. No stop or target, no bracket (notional orders are never bracketed; `order_body` skips the stop/target check for core).

## Separation from the agents

- `broker.snapshot` (default) is the active sleeve: its `open_cost` holds the core reserve (per core symbol the larger of target and market value) in place of the core positions' cost basis, so `pot_cap` = pot + realized - set-aside - core - the sleeve's positions and pending entries, never above buying power.
- `agents.execution.place_approved` refuses an agent trade in a core symbol (guard reason `core_symbol`), except a qty trade while the agent has its own open trade there, which is sent close-only (it can close, never open).
- `broker.reconcile` skips core positions (no adoption, no code watch) unless an agent trade is still open in the symbol; usage-out only touches trades with a thesis, which core trades never have.
- The context pack shows the core as its own section; core trades are left out of open trades and today's trades (`book_view` SQL), and core positions out of the positions list.

## Known gaps

- A core buy still pending counts in the ledger's pending entry cost as well as in the reserve (counted twice until it fills, seconds for a market order: safe).
- Targets use the book value from desk.db (pot as `sync_books` copies it from config at start, plus realized P&L, less set-aside); a changed preset or weights apply after a restart: new symbols are bought, dropped ones sold.
- A core trim's P&L sits on the core trade's `pnl_cents` but reaches the ledger's realized P&L (and so the book value and pot cap) only once that core trade fully closes (books README: partial closes), which a trim rarely does.
- A core symbol with an open agent trade isn't core until that trade closes: the rebalancer skips it, reconcile keeps watching the trade, the agent may close it (sent close-only) and the pack lists it. The sleeve's reserve still counts that symbol at max(target, its market value) in place of the agent's cost basis, which is close but not exact.

## Files

`plan.py` (pure planner and drift band), `rebalance.py` (snapshot, place, source tag).

## Depends on

`trading_desk.broker`, `trading_desk.guards` (`pot_cap`), desk.db `trades.source` (migration 0005).
