# daemon/usage_report

Sends the account's plan usage and each turn's cost to the usage tool, by running its `usage record` CLI (the usage package is never imported).

- `reporter.py`: `UsageReporter(run)`. `report_windows(windows)` and `add_cost(usd)` coalesce into one pending payload (latest windows, summed cost). One drain task sends it, so there is at most one `usage record` process at a time; a report that arrives mid-run goes out in the next. A failed run is logged as a warning and its payload dropped (a dropped cost is lost from the ledger). `close()` waits for the drain.
- `run.py`: `run_usage_command(args, stdin, timeout_s)` runs `uv run --project tools/usage ... usage <args>` and returns stdout; also used by `daemon.usage_guard` for `usage check`.

The windows come from the CLI's `rate_limit_event`, translated to `PlanUsage` by `agents/claude/translate`; `session/reader.py` hands it here, and adds each turn's cost delta.

Depends on: `config` (`REPO_ROOT`).
