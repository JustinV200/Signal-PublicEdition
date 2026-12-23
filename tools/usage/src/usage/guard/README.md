# usage.guard

Should new agents start? The rules behind `usage check`, and the settings they read.

- `verdict.py`: `decide` (pure) and `check_usage` (reads the state, polls `claude /usage` when asked, decides).
- `settings.py`: `usage.toml`, with defaults and a note for any bad value.

Go needs a fresh reading in any window and no window over its limit; a window the fresh reading doesn't carry doesn't block unless its stored value is over the limit and hasn't reset.

Public API (from `usage.guard`): `check_usage`, `decide`, `Limits`, `GuardSettings`, `load_guard_settings`. Depends on `usage.readings`.
