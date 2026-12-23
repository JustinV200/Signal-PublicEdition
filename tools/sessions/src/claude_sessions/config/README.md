# config

Settings for the whole tool, plus its fixed file locations.

- `Settings`: repo roots and depth, daemon and hub addresses, state folder, approval timeout (120 s), question timeout (`question_timeout_s`, 900 s: an unanswered question then counts as skipped), context thresholds, and main's restart limit (`main_restart_limit` 3 within `main_restart_window_s` 300).
- `load_settings(environ=None)`: defaults plus validated `SESSIONS_*` environment overrides. Raises `SettingsError`.
- `load_auto_close_hours(config_file=DEFAULT_CONFIG_FILE)`: `[auto_close] inactive_hours` from `sessions.toml` (`CONFIG_FILE_NAME`, in the tool's folder; optional, default 2, 0 = off). Separate from `load_settings` so a bad file only pauses auto-close; only `daemon/background/auto_close.py` calls it. Raises `SettingsError`.
- `TOOL_ROOT`, `agents_file(state_dir)`, `sessions_file(state_dir)` (the old name, read once to migrate), `daemon_log_file(state_dir)`: where `.state/` files live.
- `local_agents_dir(state_dir)`, `local_agent_dir(state_dir, agent_id)`: a local agent's own folder (its conversation and config).

Depends on: the standard library only.
