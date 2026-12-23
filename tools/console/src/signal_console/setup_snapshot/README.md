# setup_snapshot

The console's one cache of `setup status --json`, `setup autostart` and `setup list`. Every
console read of those goes through `status_cache_for(runner)`.

## Public API

- `status_cache_for(runner) -> StatusCache` (one per setup runner), `StatusSnapshot`.
- `StatusCache`: `snapshot(force=, tools=)`, `peek()`, `attach_file(path)`, `invalidate(tools)`,
  `patch_active(tools, is_active)`, `refresh(tools, jobs=)`, `refresh_soon(tools)`,
  `refresh_quietly(tools)` (background; never raises), `refresh(tools, jobs=, if_needed=)` (`if_needed` skips a read another caller just made), `list_rows(force=)`, `settled()`, `aclose()` (cancel and await background refreshes: call at shutdown), `switch_lock`, `last_error`, `is_refreshing`.
- `run_refresher(cache, state_file)`: the warm-up and the 5 min timer. `SNAPSHOT_FILE`.
- `BACKGROUND_JOBS` (3) and `FORCED_JOBS` (6): how many checks run at once.

## How it behaves

- Readers never spawn while a snapshot is held (memory, or `.state/setup-snapshot.json` loaded
  at start). A read happens when nothing is held, or tools a write `invalidate`d are dirty
  (a targeted `--only` read), or in the background.
- Refreshes run one at a time, at below-normal priority (`SetupCall.is_background`).
- Triggers: console start, a 5 min timer, after an Active switch, after a console-run setup
  write, Check again.
- A read that started before a write never undoes it (`bookkeeping.py`: generation numbers;
  `rows.py` merges). `patch_active` shows a switch at once; the targeted refresh confirms it.

## Depends on

`setup_cli` (the runner), `tool_switches.read_setup` and `state_files.read_json`.
