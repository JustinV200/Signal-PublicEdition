# updates/restart

Restarts the console server once an update (or undo) and its post-steps are done.

- `spawn.py`: `ConsoleRestarter(port, state_dir, loop)`. `__call__(sync_console)` only records the request; it's the one method the update's worker thread calls (from the post-steps). `start_pending()`, run on the server's loop once the update's reply has ended, starts `helper.py` detached (the same `launch.spawn_detached` as `console open`, output in `.state/server.log`) and stops this server 2 s later by raising SIGINT in its own process, which `asyncio.run` handles like Ctrl+C (a clean shutdown; checked on Windows).
- `helper.py`: run by file path with `python -I`, it waits up to 30 s for the port to close, runs `uv sync --frozen` in `tools/console` when asked, now that the old server has let go of its files, and starts `python -m signal_console serve --port <port>` detached. It imports only the stdlib, `launch` and `paths`, so no compiled package in the console's environment is held open during the sync. A sync that runs past 15 minutes is killed with its whole process tree (`taskkill /T /F` on Windows) and the restart goes on.

If the old server never stops, the helper gives up and says so in `server.log`; the page then shows the server as unreachable, and `console open` starts it again.

Depends on `signal_console.launch` and `signal_console.paths`.
