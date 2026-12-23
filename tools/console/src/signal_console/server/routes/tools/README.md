# server/routes/tools

`switches.py`: `GET` and `POST /api/tools/switches` (door: local). GET answers from the cached setup status (`signal_console.setup_snapshot`, no process while a snapshot is held), the registry's needs and descriptions, and the Show tab store: `{tools, checkedAt, refreshing}`. POST: Show tab alone is a store write (no setup call, no daemon call). Active runs `setup active <tool> on|off --json` (on passes `--with-needs`; off passes `--with-dependents` when `withDependents`) under the cache's switch lock, patches the cache, re-checks the switched tools in the background, then asks the daemon to reload. The reply carries `rows` (the changed tools' rows) and `checkedAt`. Show tab is refused while Active is off. `setup active` needing the owner's say about other tools is a 409 with `blockedBy`.

`reload.py`: the scoped daemon reload (`{repo}`; `{}` for an old daemon that doesn't take it), skipped when no switched tool has MCP servers or hooks in `tools.json`. A daemon that can't reload doesn't fail the switch: the reply's `reload` says so.

`status.py`: `GET /api/setup/status` (the cached setup status: `{rows, checkedAt, refreshing, error}`) and `POST /api/setup/status/refresh {tool?}` (Check again: re-reads one tool or all). Both door: local; see `signal_console.setup_snapshot`.
