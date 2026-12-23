# tool_pages/schedule

The Scheduler page's server half. One provider (`scheduler.py`); the other modules start with `_` so discovery doesn't take them for providers.

**What the page reads (four sources, one list of rows):**
- the scheduler: `scheduler list --json` (items with their words, next run, last run and ended reason), `scheduler check` (health) and `scheduler commands list` (the approval state, which blocks `tool_command` items);
- the sessions daemon: `list_waits` (an agent item and its wait make one row; a wait whose item is gone is an ended row; with the scheduler list down, waits are left out);
- every tool that offers the schedules contract (`"schedules": true` in tools.json): `<tool> schedules --json`, read only when the tool is set up and Active;
- setup's `autostart` rows, through the frame's shared `StatusCache` (no extra process).

A source that fails is one error row (`Couldn't read ...`) and its id in `failed_sources`; the rest still list.

**Mail accounts:** `read_mail_accounts()` runs `mail accounts --json` for the page's mail trigger select and keeps only each account's alias and email (at most 50); it isn't cached. It lives in `comms/_shared/mail_accounts.py` (the mail tool's group) and is imported from `comms`. `read_repos()` does the same for `sessions repos --json` (name and path, at most 200).

**One row per task:** a setup task is left out while its tool lists its own schedule rows (one writer per task), unless the task is `missing`, so "Set up again" still shows. `read_contract` returns no rows for a tool with no `tools/<tool>/pyproject.toml`.

**Caches:** tool schedules 30 s, `commands list` 60 s (failures included), both dropped by the page's own writes. The scheduler list and check are read on every view. **The 60 s nudge:** `nudge_setup` (called from `view`) starts a background `refresh_soon(["scheduler"])` when setup's held task list is older than `SETUP_FRESH_S` (60 s) or has no readable `checked_at`, and not while a refresh runs, so a task changed outside the console (a terminal, an agent, Task Scheduler) shows within about 70 s. Writes made through the console publish a `schedules` event instead (`server/schedule_events.py`).

**Token rule (`_cli.py`):** a write reads `tools/scheduler/.state/token` afresh and passes it only in the child's environment, with `--creator page`. Reads run with the variable removed. Nothing returned or logged holds it.

**Row capabilities (`_rows/capabilities.py`, pure):** every row has `can_pause`, `can_run_now`, `can_remove` (Delete, Cancel or Remove), `can_edit`, `can_restore` (a missing setup task can be set up again), `is_protected`, `why_not` (`{pause, run, remove, edit}`: words or null), `when`, `options` and `remove_impact`.
- Scheduler items: remove and edit on. Waits: Cancel always, Edit while open (words once ended or gone; an event wait's words say its trigger can't change).
- Tool rows come from the tool's schedules reply, treated as untrusted: flags only when `true`, words capped at 300, `when` and `options` only in the contract's exact shapes. `read_contract` stamps each row with the reply's `version`; a tool still on v1 can only pause and run, and its other actions read "<Tool> doesn't offer this yet".
- `changed_outside` (every row; words or null, cut to 300 characters, other types dropped): setup's `outside` for a setup row, a contract row's `changed_outside` for a tool row (the owner found its OS task's time differs from its own data). The web side shows it as a caption and a group flag.
- Setup rows: `protected` (words) blocks Pause and Remove; a missing task can only be set up again; Edit is on for `daily` and `interval` triggers; `impact` is shown in the Remove confirm.

**Writes beyond the scheduler:** `_writes.tool_set` runs `<tool> schedules set <id> --when=... --<name>=<value>` (always the `=` form). `_setup_writes.setup_autostart` runs `setup autostart <tool> ...` through `tool_switches.run_setup_write` (exclusive: `SetupBusy` when another setup change is running); the route drops the status cache after it.

**Files:** `scheduler.py` (provider), `_sources.py` (the reads), `_rows/` (pure rows, states and capabilities: `merge.py`, `item_rows.py`, `other_rows.py`, `capabilities.py`), `_advanced.py` (caps, who uses each command), `_ids.py` (request checks), `_cli.py` and `_writes.py` (running the scheduler and tool commands), `_setup_writes.py` (setup's task writes). Used by `routes/scheduler/`.
