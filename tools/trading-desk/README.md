# trading-desk

An autonomous AI trading tool: it manages a fixed pot of money per book on Alpaca (stocks, ETFs, options, crypto). Code watches the market, Haiku triages flags, Opus decides trades with a written thesis, and code enforces the pot cap, the intraday-margin rule, presets and hard risk limits whatever the model says.

- Spec: [refdocs/specs/trading-desk/spec.md](../../refdocs/specs/trading-desk/spec.md)
- Package contract: [DESIGN.md](DESIGN.md)
- Settings: [config.example.toml](config.example.toml). Copy it to `config.toml` here (gitignored) and add each book's Alpaca keys.

**Status (2026-12-07):** M1's code is in: broker and guards, books, watcher, triage/decider/reviewer, usage-out, the daemon, its local API and the CLI. Not yet run unattended for a full market day (the M1 done mark, spec section 17).

## Setup

`register.ps1` syncs the venv and registers an at-login task that runs the daemon hidden (`pythonw -m trading_desk run`); `-TaskOnly` registers just the task, `-RunNow` starts it at once. Undo with `unregister.ps1` (it also ends a running daemon; positions stay with Alpaca).

`uv run --project tools/trading-desk --frozen --no-sync trading-desk check` is the setup tool's health check, as one JSON line: whether the config loads, the migrations apply and the daemon answers. It writes nothing. The other commands (`run`, `books`, `pause`, `resume`, `golive`, `stats`) are in [src/trading_desk/cli/README.md](src/trading_desk/cli/README.md).

Runtime state lives in `.state/` here (gitignored): `desk.db`, `backups/`, `logs/`, `plans/`.

## Tests

From this folder: `uv run --frozen pytest`, `uv run --frozen ruff check .` and `uv run --frozen ruff format --check .`.
