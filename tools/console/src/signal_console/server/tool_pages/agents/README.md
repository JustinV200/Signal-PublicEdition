# tool_pages/agents

The agents group's three providers.

- `sessions.py`: `view` is each agent's worktree, next step, pending approval and update time from the daemon's `tree` op (the live stream leaves them out); `advanced` counts agents on record and reads the handoff threshold (`context-handoff-percent` of the `agents` tool) from setup. A silent daemon is a `ToolReadError`.
- `usage.py`: `view` is `signal_tasks.read_usage` of tools/usage's `usage.json` (the 5-hour, weekly and Fable-week windows, each with `changed_at`, `seen_at` and `source`; agents, sessions, age, and `last_reading`: the newest stored window and its source, for the "no reading since" words); a mid-write read serves the last good one. Reads after the first write `reading` activity rows. `advanced` is the state and errors files, the errors' last 10 lines and the sessions behind the count.
- `analysis_chamber.py`: `view` runs `analysis-chamber list` (newest first, with a failed run's `last_error` from `status <id>`, read once per update); when it fails, the tool's own `check` gives the words, fix and command. `advanced` is the daemon log folder from `tools/analysis-chamber/config.toml`. `cancel`, `run_status` and `check_run_id` serve the page's routes.

- `_usage_guard.py`: `GuardReader`, the `guard` part of the usage view: `usage check --json` (never `--refresh`), trimmed and cached 30 s; None when the tool doesn't answer.

Each module ends with `PROVIDER`. Depends on `tool_pages.frame` and, for usage, `signal_tasks`.

The package exports the chamber's `cancel`, `run_status`, `check_run_id` and `CHAMBER_PROVIDER` (its `PROVIDER`) for the cancel and run routes; nothing else is public.
