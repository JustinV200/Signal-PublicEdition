# actions/command

The `tool_command` action: one entry of the allowed commands list, started in the background.

- `tool_command.py`: `run_tool_command` reads `[commands]` once, and starts the item's entry from that same table only when it matches the latest approval (else skipped) and its tool is set up. The history says "started"; when the process ends, `RunContext.report_end` gets `end_words(name, returncode, timed_out)`: `("ran", "... finished (exit code 0)")`, `("failed", "... exited with code N")` or `("failed", "... ran over 60 minutes and was stopped")`. The daemon logs it and fires items chained on it.
- `background.py`: `new_log_file(dir, name, now)` (`<name>-<YYYYmmdd-HHMMSS>-<hex>.log`, so overlapping runs never share a log; the newest 10 per command are kept), `start_process(argv, log_file, timeout_s, on_exit)` (from the repo root, no shell, no window; a reaper thread waits and calls `on_exit(returncode, timed_out)`), `kill_tree(process)` (`taskkill /T /F` on Windows, the process group on POSIX, so the tool `uv` started dies too).
- **API:** `RUNNERS`, `run_tool_command`, `end_words`.
- **Depends on:** `actions.runner`, `commands`, `client`, `paths`.
