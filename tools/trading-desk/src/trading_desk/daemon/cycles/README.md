# trading_desk.daemon.cycles

The daemon's per-cycle logic without timers, so tests drive it with fakes (inline `offload`, scripted decider/triage, the fake Alpaca).

## Public API

- `Desk`: the wiring (settings, brokers, book ids, watcher, prices, notifier, decision log, `DaemonState`, `offload`, `clock`, `decide`, `triage`, `research` (`ResearchFn`, `None` when `[research]` is off), `brief`, `day_stats` (a `watcher.DayStatsSource`), per-book `ExitTracker`s, held symbols, sent one-off texts, `cycle_lock`); `ledger_for(book)`, `text(msg)`, `text_once(key, msg)`, `record_error(book, error)` (secrets masked). `Offload`, `DecideFn`, `TriageFn` are its callable types.
- `check_day_moves(desk)`: every streamed symbol's day stats (one snapshot call per asset class) into `Watcher.on_day_stats`; the triage timer runs it before each drain. A failed fetch is logged and skipped.
- `run_decision(desk, book, CycleRequest(trigger, flags=(), notes=(), day_stats={}))`: one decision cycle (see the daemon README).
- `triage_batch(desk, flags)` (on escalation, fetches the flagged symbols' day stats once for every book's cycle; a failed fetch is logged and the cycles run with those numbers unknown), `run_cycle_safely(desk, book, request)` (errors logged and kept on the book's status).
- `agent_call(desk, awaitable, is_answer=...)`, `run_usage_out_actions(desk)`: usage-out mode (only a result `is_answer` accepts ends it; triage passes `not r.is_fallback`).
- `research_day(desk)` (the pre-market research call through `agent_call`; never raises, so it can't block a cycle; keeps the brief on `Desk.brief` and in desk.db), `load_research(desk)` (today's stored brief at start). `build_pack` adds `Desk.brief` only while it is for the current ET day.
- `rebalance_cores(desk)`: the caller runs it in regular hours; per book once per ET day (`Desk.core_days`) `rebalance.rebalance_core` on the worker thread, skipped while paused (not when halted: the guards refuse buys, trims go). Orders tried go in the decision log under call `core`, each sent one is texted; an error is logged on the book's status and retried next tick.
- `build_pack` leaves core positions and trades out of the agent's lists and shows them in the pack's `core` section.
- `refresh_books(desk)`, `check_exits(desk)`, `stream_symbol(position)`, `ExitTracker` (`arm`, `check`, `follow_up`, `unpriced_options`; `MAX_EXIT_ATTEMPTS`), `Notice`.
- `build_pack(desk, book, view, request)` (also the price facts: a day summary per flagged symbol from `request.day_stats`, last price from the stream when it has one (the snapshot's first while that stream is in `stale_sources`), and each news flag's age and % move since publish and since the previous close; missing data is `None`, shown as "unknown"), `read_book(broker, book_id, now) -> BookView` (refresh order statuses, `books.settle_trades`, ledger, snapshot, marks; open trades with their ET open time, and `todays_trades`: trades opened or closed on now's ET day, entries that ended unfilled left out), `DaemonState`, `BookStatus`.

## Files

`desk.py`, `state.py`, `book_view.py` (one fresh read of a book), `pack.py`, `research.py`, `decision.py`, `triage.py`, `usage_out.py`, `exits.py`, `maintenance.py`.

## Depends on

The same packages as `trading_desk.daemon`, never the daemon's own top-level modules.
