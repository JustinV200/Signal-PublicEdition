# routes/scheduler

The Scheduler page's routes. Every one is local door only (pinned in `test_phone_guard.py`).

| Route | What |
| --- | --- |
| `GET /api/scheduler/history?item=&limit=` | `scheduler history` (`item` is a schedule id or `test:r-...`) |
| `POST /api/scheduler/preview {trigger}` | `scheduler preview` |
| `GET /api/scheduler/commands` | the Advanced part's data |
| `GET /api/scheduler/waits` | the daemon's open waits |
| `GET /api/scheduler/mail-accounts` | `mail accounts` (alias and email only, for the mail trigger's select) |
| `GET /api/scheduler/repos` | `sessions repos --json` (name and path, at most 200, for the start-manager Repo select) |
| `POST /api/scheduler/save {id?, item, summary?}` | add (no `id`) or edit |
| `POST /api/scheduler/pause`, `/resume`, `/delete`, `/run {id}` | the item verbs |
| `POST /api/scheduler/test-run {item}` | queue an unsaved item as a test run |
| `POST /api/scheduler/wait/cancel {id}` | cancel an agent wait through the daemon |
| `POST /api/scheduler/wait/edit {id, what?, trigger?}` | change an agent wait through the daemon's `edit_wait` (an older daemon: 502 "restart it to edit waits") |
| `POST /api/scheduler/tool-action {tool, id, action}` | pause, resume, run or remove one of a tool's own schedules |
| `POST /api/scheduler/tool-set {tool, id, when?, options?}` | `<tool> schedules set <id> --when=... --<name>=<value>` (checked time and options) |
| `POST /api/scheduler/setup-task {tool, action}` | pause, resume (also Set up again) or remove one of setup's scheduled tasks; protected and missing rows refused with words (400), setup busy 409, setup failed 502 |
| `POST /api/scheduler/setup-task/set {tool, when}` | `setup autostart <tool> set --when=...` |
| `POST /api/scheduler/commands {commands}` | replace the allowed commands (asks on the desktop; one dialog at a time) |

Every write that worked also calls `server/schedule_events.schedules_changed(services, tool)` (`scheduler` for items and waits, the tool id for tool and setup rows): it drops the provider's tool-schedule cache and publishes a `schedules` event `{id, tool, at}`, so open pages re-read at once. The same call follows a tool page's Settings save and the job hunt page's run-settings save. `run` on a tool schedule calls it too (the row's last run changes).

A scheduler CLI that printed a JSON object is answered 200 with that object unchanged (`ok` true or false); no JSON, a timeout or a daemon refusal is a 502 `{error}`; a bad body or id is a 400 before any command runs. Writes carry the write token and `--creator page` (see `tool_pages/schedule/README.md`); owner is the server's, never the page's. An activity row is written only when the CLI said `ok`, except `/commands`, which also writes a `setup` row when the change is refused.
