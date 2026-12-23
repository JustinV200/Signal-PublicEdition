# sync

`setup sync <name>|--all`: bring a venv up to date with its `uv.lock`, and say when one is behind. Never stops or starts anything.

- `command.py`: runs `uv sync --project <path> --frozen`, writes the marker, and on a held result (os error 32) reports instead of changing anything. Skips setup itself.
- `targets.py`: what can be synced: every `tools/<name>` with a `pyproject.toml`, plus `packages/mcpshim` and `packages/confirm` (the packages run as their own project).
- `holders.py`: who holds `<project>/.venv` files, read-only (PowerShell `Get-CimInstance Win32_Process` on Windows, `/proc` on Linux), and whose each is from its parent chain: the tool's own daemon, the console, the sessions daemon's agents (Signal's), or a VS Code or terminal session or another program (not Signal's).
- `plan.py`: the words: each holder and the ordered steps before and after.
- `marker.py`: `<project>/.venv/signal-synced` holds the sha256 of `uv.lock`. `setup status` (and `--json`'s `venv_hint`) shows "venv behind uv.lock" when it differs; a missing marker gives no hint. Setup's install steps (`steps/run.py`) write it too. `packages/mcpshim` has its own copy of the hashing, so keep the two in step.

- `shim.py`: `packages/mcpshim`, which the MCP servers start through with `--no-sync`. `wiring.apply_plan` syncs it and `verify.py` fails a server tool without its program.

Public API: `behind_hint`, `write_marker`, `uses_shim`, `has_program`, `is_ready`, `sync_shim`, `SYNC_COMMAND` (from `signal_setup.sync`); `run_sync` from `signal_setup.sync.command` (importing it in `__init__` would be a cycle through `autostart` and `steps`). Depends on `autostart` (to find existing tasks), `platforms`, and the standard library.
