# rcs_tool.config

Where rcs keeps its state and what `rcs.toml` may say.

## Public API

- `StatePaths(state_dir)`: every state file (`store`, `session`, `database`, `sync_log`, `watermark`, `health`, `heartbeat`, `daemon_log`, `owner`, `sent_ids`, `sends`, `owner_inbox`, `notify`, `jobs`, `lock`, `daemon_lock`). Defaults to `tools/rcs/.state/`. `REPO_ROOT` is the repo (the fast path's working directory; `main_link` finds the sessions daemon's token under it).
- `load_config(path) -> RcsConfig`: reads `rcs.toml` strictly (unknown keys raise `ConfigError`). A missing file means all defaults. `RcsConfig.engine` is `EngineSettings(command, sha256, timeout_s)`, `RcsConfig.daemon` is `DaemonSettings(poll_interval_s, alert_max_age_h)`, and `RcsConfig.owner` is `OwnerSettings(numbers, max_replies_per_hour, pending_echo_timeout_s, failed_hash_ttl_h, job_ttl_h, fast_aliases)` (`fast_aliases` is a string table here; `rcs_tool.fast` checks its targets), `RcsConfig.notify` is `NotifySettings(max_per_hour, merge_window_s, max_chars, max_urgent_per_hour)` (defaults 10, 60 s, 500, 20; `notify_settings.py`), `RcsConfig.send` is `SendSettings(enabled, confirm, max_per_hour, max_per_conversation_per_hour)` (defaults off, off, 20, 5; `send_settings.py`). The owner agent's old `[agent]` table and `owner.idle_reset_h` still load but are ignored, with a warning in the log.
- `NO_WINDOW` (the Windows no-console flag for child processes) and `LOG_FORMAT`, shared by the engine, disk check, CLI and daemon.
- `PINNED_GMCLI_SHA256`: the hash of this platform's pinned gmcli build (windows/amd64 or linux/amd64), the default for `engine.sha256`. `PINNED_GMCLI_VERSION`: that build's version (`v1.2.0`), named by `rcs status`. Both and the default command (`.state/bin/gmcli.exe` or `.state/bin/gmcli`) are in `engine_defaults.py`.

`values.py` holds the strict readers every section uses (`read_table`, `read_number`, `ConfigError`).

`engine.command` is an argv list. Its last item is the file that's hashed. Items starting with `.` resolve against `tools/rcs`.

## Depends on

The standard library only.
