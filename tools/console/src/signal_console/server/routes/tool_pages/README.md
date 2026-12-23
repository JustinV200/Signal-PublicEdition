# server/routes/tool_pages

The tool pages' routes (door: local for all; the pinned tables in `tests/server/remote/test_phone_guard.py` list them). `{tool}` must be a tool with a provider (`server/tool_pages`), else 404 `{error}`.

- `page.py`: `GET /api/tools/{tool}/page?parts=<csv>&before=<iso>` (parts: `status,settings,activity,view,advanced`, default all; each is `{ok, data}` or `{ok: false, error, fix?, command?}`, read at the same time) and `POST /api/tools/{tool}/check` (a fresh status read; writes a `setup` activity row).
- `settings.py`: `GET /api/tools/{tool}/choices?source=<source>` reads the list behind a settings Select from the tool provider's `choices` (a page part `{ok, data: {options: [{value, label, group}], missing, empty}}`, always 200; 400 for a bad source name, 404 for a source the tool doesn't have), and `POST /api/tools/{tool}/settings {values: {id: text}}` runs `setup config <tool> --set ...` once and answers setup's JSON as printed (409 when setup is busy, 502 when it printed no JSON); writes a `saved` row per saved id.
- `chat.py`: `POST /api/tools/{tool}/chat {text}` -> 202 `{id}`, through the dispatcher, tagged `[Signal console, from the <tool> page]`.
- `chamber.py`: `POST /api/tools/analysis-chamber/cancel {run}` and `GET /api/tools/analysis-chamber/run?id=`.
- `comms.py`: `POST /api/tools/mail-digest/run` (starts `mail-digest --now`; `{started, words?}`) and `POST /api/tools/brief/ack {through}` (marks the entries up to `through` seen through `signal_brief`; `{through}`).
- `hardware.py`: `GET /api/tools/audiohub/devices` -> the device list as a page part (`{ok, data}` or `{ok: false, error, fix}`, always 200); runs `audiohub devices --json`, so the page asks only on open and on Refresh. `POST /api/tools/audiohub/preview {voice}` -> `{ok, words}` (200 either way; 400 for a bad voice id): asks the running hub to speak its sample line in that voice (`hub/preview.py`), writes no activity.
- `desk/`: the desk pages' action routes (`trading-desk/pause`, `keyforge/open`, `jobhunt/run` and `jobhunt/stop`, plus the job hunt settings, notes, attachment and needs-info question routes), see `desk/README.md`.
- The Scheduler page has no routes here: it uses `routes/scheduler/` (provider in `tool_pages/schedule/`).
- `common.py`: `tool_of`, `context_for`, `activity_log`, `json_error` (a helper: `ROUTES = ()`).

The path is `{tool}` with no regex: the pinned tables compare registered paths with aiohttp's canonical ones, which drop it; only a tool with a provider passes `tool_of`.
