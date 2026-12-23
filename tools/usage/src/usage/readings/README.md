# usage.readings

How plan usage and cost get into the state file, and the `claude /usage` poll that refreshes them.

- `rate_limits.py`: reads what the status line, stream and `/usage` report.
- `tracks.py`: the stored window shape, its polled and reported tracks, and which one is the value.
- `cost.py`: the per-day agent cost ledger.
- `record.py`: `usage record`, which takes the sessions daemon's windows and cost on stdin.
- `cli_poll.py`: `claude -p "/usage"` once (throttled to `poll_minutes`); keeps the last windows on failure and logs the raw output to `.state/usage-cli.log`.
- `usage_text.py`: parses the `/usage` text into `seven_day`, `fable_week` and `five_hour` windows.

Public API (from `usage.readings`): `merge_rate_limits`, `merge_stream_windows`, `Window`, `read_stored_window`, `current_window`, `add_cost`, `cost_today`, `run_record`, `record_main`, `run_poll`, `poll_failure_note`.

Depends on `usage.store`, `usage.times`, `usage.agents`, `usage.paths` and `usage.error_log`. Imports nothing from `usage.guard`.
