# health

The console's own checks, as rows `{id, name, level, state, words, fix, command}`. `console doctor` prints them; the token-guarded `GET /api/health` sends them as `{rows: [...]}`.

Every check is a local read (files, the process table, the pipe listing), so the rows are the same with the server down, nothing is written, and no key or token is sent anywhere. No row carries a socket name, key or token; hub errors are counted, never quoted.

Levels: **fail** means the console can't work (the page isn't built, Edge is missing); `console doctor` exits 1. **attention** means it works but needs a look (server not running, another program on the port, the whiteboard off, errors in the hub's log). Every row that isn't ok has `fix`, one plain sentence, and `command` when one command fixes it (runnable as shown: from any folder for `console open`, else from the repo root).

- `row.py`: `HealthRow`, the levels, `SETUP_COMMAND` (`.\setup.cmd console`, the fix for what setup builds or writes) and `RECENT_WINDOW` (24 hours: older hub errors are history).
- `inputs.py`: `HealthPaths`, every file the checks read (this checkout's by default; tests pass temp ones).
- `report.py`: `health_rows(paths, now=None)` runs every check in display order; a check that breaks becomes an attention row.
- `server_check.py`: the server row (daemon.json's process still running, via `local_api.server_port`) and `port_row(paths)`: who listens on the port, when it isn't the server daemon.json names. It names the other checkout (or program) and has fix words that read `console open --port <a free port>`; the row has no `command`, since that text isn't runnable as shown. `console open` asks `port_row` before it starts a server.
- `port_holder.py`: `find_port_holder(port)` reads the listening-socket table and the holder's exe and command line (and its two parents', since uv's venv launcher starts the base Python as a child). Nothing connects to the port. Without elevation every pid and exe can be read; a system process's command line can't, and then the row says only that another program holds the port.
- `phone_check.py`: `Phone access`, ok `off` or `on` (`ON for <host> · 1 phone paired`), attention when `remote.json` exists but isn't valid (the door stays shut then). It reads what the files allow, not whether the door bound its port.
- `local_checks.py`: the built page, Edge, the whiteboard daemon (its `daemon.json` pid, still running and started no later than its `started_at`), and errors in the last 64 KB of `hub.log`. `venv_rows(paths)` adds the `venv` row (`Console packages`): attention `behind` only when the venv's `signal-synced` marker differs from `uv.lock`, and no row otherwise (a missing marker says nothing).

Public API: `signal_console.health` (`health_rows`, `port_row`, `HealthPaths`, `HealthRow`, the levels, `SETUP_COMMAND`). Depends on `paths`, `phone`, `state_files`, `venv_marker`, `local_api`, `open_hint`, `status` and `psutil`.
