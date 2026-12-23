# routes/tool_pages/desk

The desk pages' action routes, all local door (never on the phone) and pinned in `tests/server/remote/test_phone_guard.py`.

- `trading_desk.py`: `POST /api/tools/trading-desk/pause {book: <name> | null, paused: bool}`. 400 for a bad body (checked before any command runs), 502 `{error}` with the CLI's words when it fails, 200 `{ok}` and an activity row otherwise.
- `keyforge.py`: `POST /api/tools/keyforge/open {}`. 409 `{error}` while the model files are missing, 502 when the window can't start, 200 `{ok}` and an activity row otherwise.

- `jobhunt.py`: `POST /api/tools/jobhunt/run {}` starts the scheduled task and answers `{ok, log}` once the run's log appears (409 `{error}` when there is no task, it is off or a run is going; 504 when no log appears in 30 s; 502 otherwise). `POST /api/tools/jobhunt/stop {}` runs `stop.ps1` (409 when no run is going). Each writes an activity row.

- `jobhunt_settings.py`: `GET|POST /api/tools/jobhunt/run-settings` (the page's data, and saving `{schedule?, pause?, run?}` through `jobhunt config set`; 400 `{error}` with the CLI's words for a bad body or refusal, 502 when the CLI fails; `{available: false, words}` on a GET when there is no `tools/jobhunt/pyproject.toml`), `POST /api/tools/jobhunt/notes {text, file?}` and `.../notes/remove {id}` (`{notes, notes_unreadable}`), and `POST /api/tools/jobhunt/attachment?name=<file name>` (raw bytes streamed past the app's 64 KB body limit, capped at 5 MB: 413 over it, 400 for a bad name or content; saved only under `life/areas/job-search/attachments/`, date-prefixed, never overwriting). Each success writes an activity row. The paths say `run-settings`, not `settings`: the frame already has `POST /api/tools/{tool}/settings`.

- `jobhunt_questions.py`: `GET /api/tools/jobhunt/questions` (`jobhunt questions list --json`; `{available: false, words}` when there is no `tools/jobhunt/pyproject.toml`), `POST /api/tools/jobhunt/questions/answer {id, value, replace?}` (saves to profile.md; 400 for a bad body or refusal, 409 `{error, conflict: {id, old, new}}` when profile.md has a different answer) and `.../questions/skip {url}`. Answers are untrusted text, checked and capped before any command runs. Activity rows hold ids only.

- `browser.py`: `GET|POST /api/tools/browser/rules` (the profile's rules through `browser-rules show`, and saving `{profile, rules, base_hash}` through `browser-rules apply`, which shows the Allow/Deny dialog on this PC for any change that lets the browser do more; 400 for a bad shape before any command, 409 while a dialog is up, 502 when the command fails; the reply adds `timed_out`, and a save writes an activity row and drops the provider's held `show`) and `POST /api/tools/browser/rules/test-pattern {pattern, text}` (the match runs in the command's child, never in the console).

- `vault.py`: `POST /api/tools/vault/add {name, id, origins, confirm}`, `.../edit {id, name, origins, confirm}`, `.../password {id}` and `.../remove {id}`. Each runs `vault dialog`, which opens the vault's own window or Allow dialog on this PC (up to 480 s). The page never sends a secret: a body with a secret-looking key (password, user, token, pin, key ...) is a 400 before any command runs, and origins are checked first too. 200 `{ok, reason, words, id, name}` for every reply the vault gave (a refusal is words, not an error), 502 `{error}` when it gave no valid reply (its raw output is never passed on). No activity row: the vault's audit line becomes one.

Depends on `routes/tool_pages/common.py` and `tool_pages/desk`.
