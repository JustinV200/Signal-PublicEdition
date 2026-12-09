# trading_desk.cli

The `trading-desk` command (`python -m trading_desk` for the pythonw scheduled task).

## Public API

- `main(argv=None) -> int`, `build_parser()`.

## Commands

- `run`: the daemon in the foreground (`daemon.main()`; imported only here, so the other commands start fast). Exit 1 with one stderr line on a bad config, a second daemon, or a failure.
- `check`: the setup tool's health check, one JSON line `{words, fix, command, config, books, schema_version, db, daemon}` (`tools/setup/README.md`, "Verify checks"). Read-only: loads the config, applies the migrations to an in-memory database, and asks the daemon's API for `/status` (4 s cap). Exit 0 only when the daemon answers (`daemon: "up"`); a stopped daemon gives exit 1, `daemon: "down"`, a fix and the run command; one that answers wrongly gives "daemon not answering".
- `books`: from the running daemon, each book's mode, preset, paused/halted, equity, P&L vs the day-open mark, buying power and open positions (qty, entry, now, stop, target, usage-out action). With the daemon down: the config's books (name, mode, preset, pot, set-aside), with a note on stderr. Never keys.
- `pause <book> | --all`, `resume <book> | --all`: stop or restart new trades through the API (code exits and usage-out closes keep running; nothing is flattened). Pause lives in the daemon's memory, so a restart unpauses (printed with the result). Exit 1 when the daemon is down.
- `stats`: per book and per source tag (what started the trade: `news`, `big_move`, `day_move`, `research`, `volume_spike`, `near_stop`, `near_target`, `premarket`, `eod`, `interrupt`, `other`; `unknown` for older and adopted rows), tab-separated: open trades, closed trades, win rate (of closed trades with a recorded P&L), realized P&L total and average. Closure and P&L come from Alpaca's fills (`books.settle_trades`, run by the daemon on every book read); entries that never filled aren't counted. Reads `.state/desk.db` directly (no daemon needed) and never migrates it: a desk.db older than the code exits 1 asking for a daemon restart. No API route (adding one means a handler, route, view and client method; the CLI reads the DB on its own).
- `golive <book>`: prints the manual go-live steps and exits 2. It never changes a book's mode or touches the config or daemon: the owner flips a book live by hand (spec 7.13; the console switch is M3).

## Files

`main.py` (parser), `commands.py` (`check`, `run`, `golive`), `control.py` (`books`, `pause`, `resume`: the API-backed ones), `stats.py` (`stats`).

## Depends on

`trading_desk.config`, `trading_desk.store`, `trading_desk.books` (`source_stats`), `trading_desk.api` (client), `trading_desk.daemon` (only `run`, imported at call time).
