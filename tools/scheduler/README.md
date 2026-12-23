# scheduler

Signal's scheduler (spec 7.18): items that run one action at a time or when something happens. It holds the item model, the time trigger, the validator, the item store, the run history, the `scheduler` CLI and the daemon that fires items, with its actions (prompt main, start a manager, run a skill, message an agent's wait, run an allowed tool command, notify) and Signal's own event triggers (k06). The MCP server and its registration are here too; the outside-world event triggers (mail, texts, web pages...) are k07's.

It's standalone: it imports no other Signal tool or package. Python 3.12, uv. Its one dependency is the `mcp` SDK (the MCP server); everything else is stdlib.

## Setup

`cd tools/scheduler && uv sync`. Copy `config.example.toml` to `config.toml` to change the caps, the catch-up window or the usage limits (setup does this in a later task). Its `[commands]` list is changed through `scheduler commands set` (the page), which asks on the desktop; see `src/signal_scheduler/commands/README.md`. `scheduler daemon` runs the daemon (`python -m signal_scheduler daemon` is the same). Setup's `service` step registers it: `register.ps1` makes a per-user logon task `Signal scheduler daemon` on Windows (no admin, runs `uvw ... pythonw -m signal_scheduler daemon`, one copy at a time; it refuses if the venv isn't synced; `-RunNow` starts it, `unregister.ps1` stops and removes it and keeps `.state`), and `signal_setup.autostart.install_unit scheduler` makes a systemd user unit under `signal.target` on Linux. Both show in `setup autostart`, so `setup active scheduler off` stops it. It needs the sessions tool (`needs`), and setup's `confirm` step also syncs `packages/confirm` for the Allow dialog k05's actions use.

## Items

An item is one trigger, optional conditions, a cooldown, one action, limits, an owner and who made it:

```json
{
  "name": "Morning brief",
  "trigger": {"kind": "time", "schedule": "weekly", "days": ["mon", "tue", "wed", "thu", "fri"], "time": "08:00"},
  "conditions": {"between": {"from": "07:00", "to": "22:00"}, "only_when_away": false, "only_when_not_sleeping": true},
  "cooldown_minutes": 30,
  "action": {"kind": "prompt_main", "prompt": "brief me"},
  "limits": {"max_runs_per_hour": 2, "end_date": "2027-06-30", "max_runs": 100, "pause_during_sleep": true, "pause_during_away": false},
  "owner": "owner"
}
```

- `owner`: `owner` (the owner), `main`, or `agent:<id>` for an agent's wait.
- The store adds `id`, `created_by` (from `--creator`), `paused`, `created_at` and `updated_at`.
- **Time triggers** (all times are local wall times):
  - `once`: `"at": "2026-12-20T08:00"`
  - `every`: `"minutes": 30` or `"hours": 2`, optional `"start"`; saved without one, it counts from the save time. It keeps real elapsed time across DST.
  - `daily`: `"time": "08:00"`
  - `weekly`: `"days": ["mon", ...], "time": "08:00"`
  - `monthly`: `"day": 31, "time": "08:00"` (the month's last day when it's shorter)
  - `cron`: `"cron": "0 8 * * 1-5"` (5 fields; day and weekday both set means either matches)
- **Signal event triggers** (`triggers/signal/`); each is checked one way, which `preview` prints as `checked`:
  - `agent_finished` / `agent_approval`: `"agent": "any_manager" | "main" | "<agent id>"`. Arrives as it happens (the sessions daemon's stream).
  - `item_done`: `"item": "<schedule id>", "when": "finishes" | "fails" | "either"` (chaining). Arrives as it happens. A loop is refused at save; a running chain stops after 5 links.
  - `usage_near_limit`: `"window": "five_hour" | "weekly" | "either"`, optional `"at_pct"` (default: `[usage]`'s limit). Polled.
  - `tool_down`: `"tool": "any" | "<tool id>"` (from `setup status --json`). Polled.
  - Polled kinds take an optional `"every_minutes"` (default 10, at least `min_interval_minutes`).
- **Action kinds**: `prompt_main` {prompt}, `start_manager` {prompt, repo, model?}, `run_skill` {name, args?}, `tool_command` {command: an allowed command's name}, `notify` {channels: phone/voice/brief, text, hand_to_main?}, `message_agent` {agent, text?} (only on an item owned by `agent:<agent>`, made by the sessions daemon). An event's payload reaches main or an agent only inside `<untrusted_event_payload>`.
- **Limits from config:** a repeat or cron may not run more often than every `min_interval_minutes` (5), and `max_runs_per_hour` can't go over `global_runs_per_hour` (30). Text fields are capped (a prompt at 4,000 characters).

## CLI

`scheduler list|show|add|edit|pause|resume|delete|run|history|preview|check [--json]`, `scheduler commands list|set`, `scheduler daemon` and `scheduler mcp` (the MCP server for main, see `src/signal_scheduler/mcp/README.md`).

- Read commands: `list` (`--json` adds to each item `trigger_words` (a chain names the schedule it follows), `checked`, `next_run` (null when paused or ended), `last_run` (the newest history record) and `ended` (words when it is done for good), for the console's Scheduler page), `show <id> [--count N]`, `history [--item ID] [--limit N]`, `preview [--count N]` (reads a trigger as JSON on stdin and prints its words, next runs and, for an event, how it's checked: `checked` is `{"method": "subscribe"}` or `{"method": "poll", "minutes": N}`, null for time), `check` (the one-line JSON health line `setup status` reads; exit 1 with a fix while the daemon is down) and `commands list` (the allowed commands, whether they're approved and `tool_clis`, the tools a command may start; never the hashes).
- Write commands need `--creator page|main|agent:<id>` and the write token:
  - `add` reads an item as JSON on stdin.
  - `edit <id>` reads changed fields on stdin and merges them; a field sent as `null` is removed.
  - `pause <id>`, `resume <id>`, `delete <id>`.
  - `commands set` reads the allowed commands list on stdin, asks on the desktop, and saves and approves it only on Allow.
  - `run <id>` or `run --item-json -` (a test run of an unsaved item on stdin) queues a request in `.state/run-requests/`. The CLI never runs anything; the daemon takes the request and runs it through its guards.
- Field errors come back in words, one per field (`trigger.cron: The hour field's '25' is out of range (0 to 23).`). With `--json`: `{"ok": false, "errors": {field: words}}`.
- Exit codes: 0 done, 1 refused or invalid, 2 bad arguments.

## Skill

`skills/watcher-builder/` is a tool skill that setup installs into `~/.claude/skills/` while the scheduler is wired (see `tools/setup/README.md`, Tool skills). It turns a plain-English request into an item through the MCP server (preview, then add once the user confirms), reads the allowed commands with `scheduler commands list --json`, and writes nothing else.

## The write token

The daemon writes a fresh random token to `.state/token` when it starts (`store.write_new_token`). Every write command needs the caller to pass it in `SIGNAL_SCHEDULER_TOKEN`; the CLI compares it in constant time and never reads the file on the caller's behalf. With no token file (the daemon hasn't started) every write is refused. Only trusted callers read the file and pass it (the console, the scheduler's MCP server, the sessions daemon), so an agent's shell can run the CLI but can't write. Agents are kept away from `.state` only by the same deny rules as the sessions token, which have known gaps (phase 2 plan D14).

Known gap: a queued run (`.state/run-requests/`) carries no token. The daemon takes any well-formed request file there and trusts its `creator`, so anything that can write `.state` can queue a run now, or a test run of an unsaved item, as any creator. That is no wider than the token's own gap (whatever can write `.state` can read the token), and every run still goes through the guards. TODO: sign each request with the token, or take runs over an authenticated channel (phase 2 plan D14).

## The daemon

`scheduler daemon` (`daemon/`): one per PC (`.state/daemon.lock`). At start it writes a fresh token, then every 5 s:

- fires each unpaused item's due time slot. A slot missed while the PC was off runs once if it's under `[daemon] catchup_hours` (12) late; older ones are logged as missed. A crash mid-run leaves the slot due again; a handled slot never runs twice.
- takes queued Run now and test runs.
- fires event items (`daemon/watch.py`): agent events from the sessions daemon's stream (a second thread), chain events from its own runs, and polls on each item's beat. A repeated event counts once; the cooldown applies as for any run.
- runs every run through the guards (`guards/`): the item's limits and per-hour cap, the global cap, its cooldown and hours, sleep and away conditions and pauses (`sleepmode status --json`, `brief away status --json`), and the usage guard for runs that start agent work. A skip is logged in history with its reason in words.
  - **Usage guard:** an agent run (prompt to main, start a manager, run a skill, message an agent, a notify with `hand_to_main`) asks `usage check --json --refresh` (limits from `[usage]`, default 90%). On pause or unknown it is skipped as "paused by the usage guard: <the usage tool's words>". Other items never ask.
  - **It fails closed:** if the usage tool is missing, errors, times out or prints no verdict, agent runs are skipped as "couldn't ask the usage tool (...), so usage is unknown". The fix is to set up usage (`setup sync usage`, then check `usage check --json` works).
  - **Turning it off:** `setup config usage --set guard.pause_when_unknown=no` (or the console's Usage page, Settings) makes an unknown reading go by today's cost instead of pausing. That doesn't help when the usage tool itself is missing; set it up.
- the actions (`actions/README.md`): `prompt_main` asks the sessions daemon for main and sends it the prompt in a `[Signal schedule]` frame naming the item, its owner and its creator: the owner's standing request, never an answer to an approval, a question or a text code (`actions/prompt_main.py`); `start_manager`, `run_skill`, `message_agent`, `tool_command` and `notify` follow. A run that reached an agent carries a `link` in its history record.
- `notify/` sends phone, voice and brief notes through the rcs, audiohub and brief CLIs, rerouting a voice note the hub drops (away: phone, asleep: brief); the `notify` action uses it.

## State

`tools/scheduler/.state/` (gitignored):

- `items.json`: `{"items": [...]}`, changed only under `items.json.lock` (an OS file lock; a second writer waits up to 10 s) and written atomically.
- `history.jsonl`: one run per line (`at`, `item_id`, `trigger`, `result`, `reason`, `link` when the run reached an agent, and `event` (`title`, `payload` cut to 4000 characters, `cut`) on a fired event's runs), trimmed by age and size (`[history]` in config).
- `commands.approved` (the latest approved list's hash and time; each approval replaces the last) and `command-logs/` (each allowed command run's output, `<name>-<time>-<hex>.log`, the newest 10 per command kept).
- `token`, and `run-requests/` (one JSON file per queued run, removed when the daemon takes it).
- `runs.json`: the daemon's run memory (each item's handled slot, last run, run count and last hour's runs, and an event item's last poll, poll memory and seen event keys); `daemon.lock` and `daemon.log`.

## Package layout

`src/signal_scheduler/`:

- `checks/`: shared field checks and the check context.
- `items/`: the item's fields, owners, creators, ids and its one-line summary.
- `triggers/`: trigger kinds by discovery; each `triggers/<group>/` exports `KINDS`. `triggers/time/` is the time trigger (cron parser, next runs, words, schema); `triggers/signal/` is Signal's own event triggers.
- `actions/`: action kinds. Only `schemas.py` registers `KINDS` (every kind's schema); the modules that run actions (`prompt_main.py`, `start_manager.py`, `run_skill.py`, `message_agent.py`, `notify.py`, `command/`) export `RUNNERS` (kind name to runner), found by discovery.
- `validate/`: the one validator for every entry point.
- `store/`: items, the file lock, atomic writes, the token and the run queue.
- `history/`: the run history log.
- `cli/`: the `scheduler` command.
- `daemon/`: the daemon: ticks, due slots and catch-up, queued runs, event items, the run memory.
- `guards/`: the checks every run passes.
- `client/`: the sessions daemon client (a copy of rcs's) and the runner for other tools' CLIs.
- `notify/`: phone, voice and brief notes.
- `commands/`: the allowed tool commands: the list, the tool CLI table, the approved-hash check, the dialog child and the guarded setter.
- `mcp/`: the `scheduler mcp` server (schedule_* tools for main).

## Tests

`uv run --frozen pytest`. The DST cases use `America/New_York`, so the dev group pulls `tzdata` on Windows.
