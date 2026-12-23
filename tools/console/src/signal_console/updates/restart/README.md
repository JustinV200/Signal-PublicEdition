# updates/restart

Restarts the console server once an update (or undo) and its post-steps are done.

- `spawn.py`: `ConsoleRestarter(port, state_dir, loop)`. `__call__(sync_console)` only records the request; it's the one method the update's worker thread calls (from the post-steps). `start_pending()`, run on the server's loop once the update's reply has ended, starts `helper.py` detached (the same `launch.spawn_detached` as `console open`, output in `.state/server.log`) and stops this server 2 s later by raising SIGINT in its own process, which `asyncio.run` handles like Ctrl+C (a clean shutdown; checked on Windows).
- `helper.py`: run by file path with `python -I`, it waits up to 30 s for the port to close, runs `uv sync --frozen` in `tools/console` when asked, now that the old server has let go of its files, and starts `python -m signal_console serve --port <port>` detached (or restarts the unit, below). It imports only the stdlib and the stdlib-only `launch`, `paths`, `systemd_unit` and `venv_marker`, so no compiled package in the console's environment is held open during the sync. A sync that runs past 15 minutes is killed with its whole process tree (`taskkill /T /F` on Windows) and the restart goes on.

## As a systemd user service (Linux)

There is one console, and it is systemd's when its unit is installed. When in doubt the old server stays.

- `spawn.own_unit()` names the service this server runs as (its cgroup, and the unit's main process is this one or `uv run` above it). If systemd can't say, the restart is refused.
- The helper must run in a scope of its own, or systemd would stop it with the unit. `start_pending` waits until it has left the unit's cgroup; with no scope, the restart is refused.
- The helper then runs `systemctl --user restart --no-block`. If that fails or times out, it starts a server itself only when the port is free.

A refused restart leaves the old server running the old code, with the reason in `server.log`.

If the old server never stops, the helper gives up and says so in `server.log`; the page then shows the server as unreachable, and `console open` starts it again.

Depends on `signal_console.launch`, `signal_console.paths`, `signal_console.systemd_unit` and `signal_console.venv_marker`.
