# server/routes/commands

Routes that run a command on the owner's click and stream its output to the page as NDJSON: `{"line": "..."}` per output line, then `{"exit": <code>}`.

- `ndjson.py`: `open_ndjson(request)` starts the reply and returns a `send(record)`; `close_ndjson(response, send, code)` writes `{"exit"}` and ends it (a page that went away is ignored).
- `setup.py`: `POST /api/setup/run {command, ...}` runs one setup CLI command (`signal_console.setup_cli`); 400 for a bad request, 409 while another writing command runs. `status`, `list` and the bare `autostart` come from the snapshot cache (`setup_cached.py`; `fresh: true` forces a read); a writing command invalidates its tools in the cache afterwards. `POST /api/setup/terminal {tool, step}` opens a terminal on `setup.ps1 step <tool> <step>` (400 for a bad id).
- `updates.py`: the public edition's update button (`signal_console.updates`), every route 404 outside the public edition. `GET /api/updates` and `POST /api/updates/check` return the state `{available_in_edition, state, behind, ahead, dirty, conflicts, checked_at, message, running, can_undo, last_result}`; `POST /api/updates/apply` and `POST /api/updates/undo` stream the job's log (exit 0 worked, 1 didn't; 409 while one runs, when no clean update waits, or when there's nothing to undo); `GET /api/updates/prompt` returns `{prompt}` for Hand to Claude. The job runs in a worker thread and finishes even if the page leaves. Only after the reply's `{"exit"}` is written and the reply ended does the route call `UpdateService.stream_ended()`, which starts the console's restart, so the page always reads the result first.

Every route here is local-only (door `local`): the phone door never has them. Each module declares them in `ROUTES` (`ndjson.py`'s is empty), which the registry finds (`../registry.py`).

Public API: none; the routes are found through the registry. Depends on `aiohttp`, `setup_cli`, `updates`, `server.services` and `server.routes.json_body` and `registry`.
