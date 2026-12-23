# trading_desk.daemon

The asyncio daemon that runs every configured book unattended (spec 10, 14, 16). `trading-desk run` and the at-logon task (`register.ps1`) start it; it serves the local HTTP API (`trading_desk.api`) on the same loop.

## Public API

- `main() -> int`: the foreground daemon (`trading-desk run`). Opens the rotating log (`LOGS_DIR/daemon.log`) first so a bad config is logged too (under pythonw that's the only trace), loads config, re-opens the log with every `Settings.secret_values()` masked, takes the one-daemon lock (`STATE_DIR/daemon.lock`), runs until Ctrl+C. 1 on a bad config, another daemon or a failure, each also printed as one stderr line (secrets masked; nothing shows under pythonw).
- `run_daemon(settings, *, stop_event, state=None)`: the same inside an existing loop; set `stop_event` to stop (positions are left as they are).
- `DaemonState` (`books`, `is_usage_out`, `stale_sources`, `set_paused(is_paused, book=None)`, `can_trade(book)`) and `BookStatus` (`is_paused`, `is_halted`, `last_cycle`, `last_trigger`, `last_error`): the in-process status the API reads. Pause stops new trades only; code exits and usage-out closes go on, nothing is flattened. Pause isn't stored: a restart starts every book unpaused.
- `DaemonRunningError`.

## Start-up

`open_db(DB_PATH)` -> `books.sync_books` -> `broker.connect_book` per book -> the watcher gets the `[stream]` watchlists (`watchlist_stocks`, `watchlist_crypto`; set once, refreshes only replace held symbols, so an empty book still streams, news-polls and flags them) -> the local API starts (`api.serve_api(views.api_handlers(desk), STATE_DIR)`: `STATE_DIR/api.json` holds its port and token until the desk stops) -> per book a fresh read (order statuses, ledger, snapshot, equity marks) and `broker.reconcile` (adopt orphans, re-arm code watches) -> the watcher gets the held symbols (crypto as `BASE/QUOTE`) and every watch -> today's stored research brief, if any (`load_research`) -> the cached earnings (`load_earnings_cache`) -> timers start.

## Timers (`loops.py`)

| Timer | When | Does |
|---|---|---|
| feeds | always | `feeds.run(watcher)`; a crash (`ExceptionGroup`, caught with `except*`) is logged and restarted, backoff 5 s doubling to 5 min, reset after a run longer than 5 min |
| triage | `triage_batch_seconds` 9:30-16:00 ET on trading days, else `overnight_triage_seconds`; each wait is cut at the next open or close (`schedule.triage_seconds`) | `check_day_moves` (streamed symbols' snapshots -> day-move flags), `watcher.drain()`; with flags, Haiku triage, cadence adds, escalation -> the flagged symbols' day stats fetched once (`Desk.day_stats`), then a decision cycle for every book |
| schedule | `premarket_time`, `eod_time` (ET) on trading days (holidays skipped; on an early close the EOD run moves with the close, 13:00 close -> 13:15) | a decision cycle for every book; after the EOD one, every book's daily summary (`summary.py`); a run missed while the daemon was down isn't made up, and one found more than 30 min late is skipped when the PC slept ("PC asleep" text) or it is the pre-market run ("late" text), while a late EOD run with no sleep (the calendar loaded late and moved its slot) still runs, with a warning logged and no text; after a sleep only the latest run already due counts (the schedule timer collects the due slots and handles the last, `scheduled/timers.py`; the first missed one is texted as skipped too), so one still under 30 min late runs (waking at 16:20 skips 9:00 but makes 16:15, waking Tuesday 9:10 makes Tuesday's 9:00). The daily summaries go after any run handled past today's `eod_time`, for the ET day of that run's one clock reading, so a skipped EOD run, or a PC asleep through both runs, still sends them. Paused timers and moved times (the owner's `trading-desk schedules` overrides) are in `scheduled/README.md` |
| research | `[research] time` (ET, default 08:30) on trading days, only when `[research] enabled` | `research_day`: the Opus web researcher (`agents.research`) with the watchlists, held symbols split into agent trades (reviewed) and core (not), and the watcher ranking; the brief is stored in desk.db and put in every book's pack for the rest of that ET day. Any failure is logged and the desk decides without ideas; a call still running at `premarket_time` just misses that run; one found more than 30 min late (PC asleep) is skipped with a log line; after a sleep spanning days only the latest slot counts (`schedule.latest_research`), so today's still runs if under 30 min late |
| earnings | every 60 s on trading days (holidays skipped via the market calendar), only when `[fundamentals]` is on with a key | `refresh_earnings`: the due Finnhub fetch slot (06:00 ET calendar and EPS surprises, before the pre-market run; 10:00 and 17:00 ET calendar only), stored in desk.db so a restart doesn't refetch; `earnings_reported` and `earnings_soon` flags into the watcher. Its own timer since a round takes a while (about 1 s per call, up to 2 calls per stock: watchlist, held, streamed and research-idea stocks, options as their underlying) |
| exits | every 5 s | crossed code exits at the latest streamed price (a timer, not a per-tick hook: placing blocks on the broker); one book's failure is logged on its status, the others still run |
| maintenance | every 60 s | re-read books (marks, halted flag, held symbols, watches), exit follow-ups, in regular hours each book's core rebalance once per ET day (`cycles.rebalance_cores`: code only; skipped while paused; a failure is retried next tick and resumes the same-day orders), stale sources, usage-out actions while out, the pass digest when due (`cycles.send_digest`), `backup_db` once per ET day; any error on one book (refresh, usage-out) is logged on its status and the other books still run |

Every tick catches its own errors; a timer task that still ends with an error is logged (`timer <name> stopped`).

## Decision cycle (`cycles/decision.py`)

Skipped when paused or halted; a pause that lands while the decider runs drops that cycle's approved trades. Fresh read -> `ContextPack` (flags mapped to `FlagLine`; triage reasons ride as `triage_note` flag lines, which `render_pack` frames untrusted; KG takeaways are only logged until M2) -> `decide_and_review` (with `settings.leveraged_etfs` in `DeciderConfig`) -> `place_approved` -> one decision text per cycle (each trade's outcome and the decider's reason; a pass goes in the digest; `cycles/activity.py`), or a text per order sent when `[notifier] decisions` is off, each limit trip once per book, limit and ET day, `books.set_halted` on `halt_book`. After every book's EOD cycle the schedule timer calls `summary.send_daily_summary` (its own fresh read; on an error the owner gets one short "<book> daily summary unavailable: <masked error>" text, and the error is logged and kept on the book's status), so the text goes even when the cycle was skipped or failed: `notify.daily_summary_text` once per book and ET day with orders the desk sent today (`books.orders_since(day_start)`), P&L = equity minus the day-open mark, equity, and "(halted)"/"(paused)" when so; the decider's own summary is only logged. The pack's watchlist is the watcher's ranked symbols, then streamed symbols with no bars yet (score 0), up to 15. One cycle at a time (`Desk.cycle_lock`). Stored errors (`BookStatus.last_error`, via `Desk.record_error`) have every configured secret masked.

## Usage-out (`cycles/usage_out.py`)

Every model call goes through `agent_call`. `UsageExhausted` enters the mode (one text) and runs `execution.run_usage_out` for every book at once, then every maintenance tick; each finished close is texted once. The next model call that answers (a triage batch, a decision cycle or a research run; there is no probe call) ends it (one text). A triage call that fails some other way returns triage's fallback (`is_fallback`), which doesn't end it (`agent_call(..., is_answer=...)`).

## Code exits (`cycles/exits.py`)

`ExitTracker` per book: `books.breached_exits` over the armed watches; each hit is sent with `broker.place` (close-only) and disarmed. An exit Alpaca is still working is read back each maintenance tick (`place` again resumes by id). Canceled/expired/rejected: alert, attempt + 1, re-armed (fires again while the level holds); after `MAX_EXIT_ATTEMPTS` (3) dead orders the trade is given up with one "close it by hand" text and never re-armed (until a restart). Not sent (no quote, broker error): alert once per attempt, left disarmed until the next maintenance refresh re-arms it (retried once a minute). Option watches with a stop or target are texted once ("no live price"): options aren't streamed, so their exits can't fire (`TODO` in `exits.py`). Nothing held: done. Crossed watches with no known asset class: alert once. Attempts live in memory (books README, known gaps).

## Threads

desk.db and every broker call run on one worker thread (`Desk.offload`; a sqlite3 connection belongs to its thread). Model calls, the watcher and timers run on the event loop; texts go through `asyncio.to_thread`.

## Not verified without a live market

- The whole loop against real Alpaca streams, paper orders and the Agent SDK.
- Market holidays and early closes use Alpaca's `GET /v2/calendar`; not yet seen against the live endpoint (the fake API stands in for it in tests).
- Code exits outside regular hours (a market close-only order for equities may be refused or queued by Alpaca).
- `BookNumbers.cash` uses `non_marginable_buying_power` (BookState has no cash field).
- Option positions aren't streamed, so their code exits have no price yet (the owner is texted once per trade).
- The big-win text (spec 7.12) isn't sent yet (`TODO` in `cycles/maintenance.py`, M3).
- The daily summary doesn't go to the brief yet (`TODO` in `summary.py`; `notify.brief` is a stub).
- The watchlist is the fixed `[stream]` lists; Alpaca most-actives is a `TODO` (`config/watch.py`).

## Files

`run.py`, `loops.py`, `schedule.py` (pure ET math), `market_calendar.py` (Alpaca holiday/early-close calendar: 45 days ahead and 37 back (`PAST_DAYS`, for the premarket idle-cash count's past holidays) fetched into `Desk.calendar`, refreshed when under 14 days remain, retried every 10 min after a failure; on failure or beyond its window schedule math falls back to weekdays only with a logged warning; crypto triage runs 24/7 regardless, but scheduled decision runs, research and the core rebalance skip holidays like weekends), `summary.py` (EOD daily summary), `views.py` (the API's `/status` and `/books` replies and pause handler), `prices.py` (`PricedWatcher`: watcher + last price), `logs.py`, `lock.py`; `cycles/` (per-cycle logic, see its README), `scheduled/` (the schedule and research timers, see its README).

## Depends on

`trading_desk.config`, `store`, `books`, `broker`, `rebalance`, `watcher`, `fundamentals`, `notify`, `api`, `agents.runtime`, `agents.triage`, `agents.context`, `agents.decider`, `agents.research`, `agents.review`, `agents.execution`, the standard library (`msvcrt` on Windows, `fcntl` on POSIX).
