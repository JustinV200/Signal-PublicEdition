# usage

Keeps one small JSON file current with the owner's Claude Code usage: the 5-hour, weekly and Fable-week rate-limit windows, today's agent cost, and how many subagents are running. The whiteboard and console read that file, and the guards ask `usage check` whether new agents may start. Stdlib plus `tzdata` (read only by the `/usage` parser), Python 3.12, uv.

It never reads the OAuth credentials file or anything under `~/.claude`. Its only inputs are the JSON that Claude Code pipes to the status line and hooks on stdin, what the sessions daemon sends to `usage record`, and what `claude -p "/usage"` prints.

## Sources

In order of trust (all three feed one merge; see below):

- **The `/usage` poll** (`usage poll`, and `usage check --refresh`). `claude -p "/usage"` prints the same numbers as the CLI's /usage screen, for example `Current week (all models): 40% used · day 3 of 7 · resets Jan 10, 9am (UTC)`, plus a `Current week (Fable)` line. Lines are parsed into `seven_day`, `fable_week` and a 5-hour window (a `Current session` line, or a label with `5-hour`/`5h` inside or outside the parentheses; its exact wording is unconfirmed); the rest is ignored. A `Current ...` line that parses to nothing while others do is written to the log, so a wording change shows up. Stored with `source: "claude /usage"`.
  - It runs from `.state/neutral/` (no repo settings), with `ANTHROPIC_API_KEY` removed and `MSYS_NO_PATHCONV=1` set: Git Bash otherwise rewrites the `/usage` argument into a Windows path. It has a 60 s timeout and runs at low priority with no window.
  - At most one poll per `poll_minutes` (5). The console calls `usage poll` every 5 minutes (its `usage_poll` timer), so readings stay fresh with no agent running.
  - A failed poll (non-zero exit, timeout, unparseable text, no `claude`) keeps the last stored windows and sets `cli_error` and `cli_error_at`; `usage show` and `check --json` then say "The last /usage poll failed at HH:MM: <reason>; showing the older reading." The raw output (4 KB per entry) goes to `.state/usage-cli.log`, kept near 200 KB.
  - The reset time's year is the first of this year or next that isn't long past. Its zone name needs a time zone database, which Windows lacks, so the `tzdata` package (pure data, loaded only when a poll parses) is the tool's one dependency; the status line and hooks never import it. A name that still can't load falls back to this PC's zone, unshifted. The call passes `--no-session-persistence`, so polling saves no session files.
- **Status line** ([docs](https://code.claude.com/docs/en/statusline)). The stdin JSON has `rate_limits.five_hour.used_percentage` (0-100) and `rate_limits.five_hour.resets_at` (Unix epoch seconds), and the same for `seven_day`.
  - `rate_limits` is there only for Pro and Max subscribers, and only after the session's first API response. Either window can be missing.
  - The command runs at session start, after each assistant message, and every `refreshInterval` seconds (minimum 1). Updates are debounced at 300 ms, and a run still going when the next one starts is cancelled.
  - Whatever it prints is the status line, so it prints `5h 42% · wk 18% · 2 agents (5 all)`: this session's subagents, then the total across sessions when it differs.
- **`SubagentStart` / `SubagentStop` hooks** ([docs](https://code.claude.com/docs/en/hooks)). Their input has `session_id`, `agent_id` and `agent_type`.
  - `SubagentStart` fires again when a subagent resumes, and for each message an agent team teammate handles.
  - `SubagentStop` also fires for Claude Code's internal agents (prompt suggestions, `/btw`).

- **Agent stream** (`usage record`). The sessions daemon sends the `rate_limit_event` the Claude Code CLI emits in stream-json (`rate_limit_info.unifiedWindows`, marked `@internal`, so it may change), and each turn's `total_cost_usd`. Either window can be missing from an event (a live one held only `seven_day`): a missing window is no reading, never 0, and the other keeps its own last value and age. Events come only while agents make API calls.

## Setup

1. `setup sync usage` (from the repo root).
2. Add the status line to your user settings, `~/.claude/settings.json`, so every session reports usage:
   ```json
   {
     "statusLine": {
       "type": "command",
       "command": "uv run --project /path/to/Signal/tools/usage --frozen --no-sync python -I -m usage.statusline",
       "refreshInterval": 30
     }
   }
   ```
   - On Windows the command runs through Git Bash (or PowerShell without it), so the path needs forward slashes. Backslashes get eaten and the line goes blank.
   - `-I` (isolated mode, which includes `-P`) keeps the session's cwd and `PYTHONPATH` off `sys.path`. The status line runs in every repo, and without `-I` a stray `json.py` in one would shadow the stdlib: the line would crash, and that file would run.
3. Add the hooks to `.claude/settings.local.json`, next to its other keys:
   ```json
   {
     "hooks": {
       "SubagentStart": [
         {
           "hooks": [
             {
               "type": "command",
               "command": "uv",
               "args": ["run", "--project", "${CLAUDE_PROJECT_DIR}/tools/usage", "--frozen", "--no-sync", "python", "-I", "-m", "usage.hook"],
               "timeout": 5
             }
           ]
         }
       ],
       "SubagentStop": [
         {
           "hooks": [
             {
               "type": "command",
               "command": "uv",
               "args": ["run", "--project", "${CLAUDE_PROJECT_DIR}/tools/usage", "--frozen", "--no-sync", "python", "-I", "-m", "usage.hook"],
               "timeout": 5
             }
           ]
         }
       ]
     }
   }
   ```
   - `args` runs it in exec form, with no shell. `-I` is there for the same reason as on the status line.
   - The hooks are left synchronous on purpose. `async: true` is supported, but each async run is its own background process, so a stop could land before its start and leave a phantom agent for 2 h. A run takes about 90 ms.
   - With no `matcher`, the hooks fire for every agent type.

Both need the folder's workspace trust accepted in interactive sessions.

## The state file: `.state/usage.json`

```json
{
  "five_hour": {"used_pct": 42.3, "resets_at": "2026-10-20T02:28:55-04:00", "changed_at": "<ISO>", "seen_at": "<ISO>", "source": "stream",
    "polled": null, "reported": {"used_pct": 42.3, "resets_at": "...", "changed_at": "<ISO>", "seen_at": "<ISO>", "source": "stream"}},
  "seven_day": {"used_pct": 18.0, "resets_at": "2026-10-24T00:28:55-04:00", "changed_at": "<ISO>", "seen_at": "<ISO>", "source": "claude /usage",
    "polled": {...}, "reported": {...}},
  "fable_week": {"used_pct": 8.0, "resets_at": "2026-10-24T00:28:55-04:00", "changed_at": "<ISO>", "seen_at": "<ISO>", "source": "claude /usage",
    "polled": {...}, "reported": null},
  "cost_by_day": {"2026-10-20": 12.34},
  "cli_poll_at": "<ISO>", "cli_error": null, "cli_error_at": null,
  "active_subagents": 1,
  "sessions": {
    "<session_id>": {
      "agents": [{"id": "agent-1", "type": "Explore", "seen_at": "<ISO>"}],
      "updated_at": "<ISO>"
    }
  },
  "updated_at": "<ISO>"
}
```

- Times are ISO 8601 local time with the UTC offset. A window is `null` when it isn't known. `fable_week` is reported only: it never affects go/pause.
- `active_subagents` is the total over all sessions.
- `cost_by_day` is the daemon agents' cost in USD (API prices) per local day, the newest 8 days.
- A window's `changed_at` is when its `used_pct` or `resets_at` last changed. Re-sending the same values keeps it.
- A window's `seen_at` is when a reporter last saw it grow or confirmed it (a stream or /usage reading always counts; a status line re-send of a cached value doesn't), and `source` is `status_line`, `stream` or `claude /usage`. An older window without them reads as `seen_at = changed_at`, source `status_line`.
- A window's `polled` and `reported` are its two tracks (see below), each with the five fields above or `null`. The outer fields are the window's value at the last write, so a display can lag `usage check` until the next one. A window with neither key (an older file) counts as `reported`, whatever its `source`.
- `updated_at` is the last write by any status line, hook, `usage record` or poll. A run that changes nothing doesn't write, so it's the time of the last real change.

### How values are merged

- **The poll and the other reports are kept apart.** Usage is account-wide, but each session only knows the values from its own last API response, and an idle session re-sends those on every refresh. Usage only grows within a window, except after a plan reset, which only `/usage` (it asks the server) can tell from a late reading. So each window has two tracks:
  - `polled` is the last good `/usage` reading. Only a poll changes it, higher or lower, and it's timed from when the poll started. A poll that started before the stored one is discarded, even if it finishes last (unless the stored time is over 1 minute ahead of the clock).
  - `reported` is one reading from the stream and status lines: for the same window (reset times within 5 minutes) the higher percentage wins. Across reset times it depends on `polled`: with one, the higher percentage still wins (a plan reset can move the reset time); without one, the later reset time is a newer window. The loser is discarded. The winner's `source` is kept, and `seen_at` moves on any stream reading or any raised value.
  - The window's value is `polled` while it is trusted: from 1 minute before to 15 minutes after its time (`POLL_SKEW`, `POLL_TRUST`). Otherwise the higher of the two tracks wins, whatever their reset times. Readings that arrive during trust are still merged into `reported`. So after a plan reset, if no poll works for 15 minutes, the old high report pauses again until the next good poll. A window `/usage` doesn't print has no `polled` track and can't drop before it ends. Setting the clock back can make an old poll trusted again for up to 16 minutes, starting when the clock reaches that poll's time again, which can be as long after the change as the clock was set back.
- **Known limit: the loser can outlast the winner.** When readings with different reset times compete, only the higher is kept. Once its reset time passes, the window falls back to the last polled value, so it can say go until the next live report or good poll. It needs a plan reset that moved the reset time, and polls failing. The same can happen earlier, if the polled window ends and a low report with a later reset time arrives.
- **Known limit: freshness.** A new, low status line value can make an old poll look fresh for up to `fresh_minutes` (30).
- **A reset time beyond the window's length** (5 h or 7 d, plus the 5-minute tolerance) is bogus. An incoming window with one is dropped, and an already-stored one is treated as absent, so it can't beat real readings via "later reset wins" or make `usage check` go.
- **A window a session doesn't send** keeps the known value until its `resets_at` passes. Then it's dropped.
- **Subagents** are a set per session: a start adds the id (a repeat start just refreshes it), and a stop removes it. An agent not seen for 2 hours (`STALE_AGENT_HOURS`) is pruned on every write (each hook event and each status line refresh), because an agent killed with TaskStop, or whose session died, never fires its stop. (Trade-off: a live agent that runs over 2 hours without a resume drops out of the count until its next start.) A session with no agents left is dropped.

### Concurrency

Several sessions write at once. Every write takes `.state/usage.json.lock`, reads, merges, then writes a per-process temp file and `os.replace`s it.
- A lock older than 2 s (`STALE_LOCK_S`) was left by a killed run, so it's broken.
- The status line waits up to 1 s for the lock, then skips that update (it runs again soon) and prints the numbers merged in memory. The hook waits up to 3 s, past the stale age, so a dead writer's lock can't cost it a start or stop.
- Breaking a lock can, rarely, let two writers in at once, and one update is lost. See the `shortcut:` comment in `store.py`.

Readers need no lock, because they only ever see a whole file. They should still:
- open, read and close the file quickly. Windows can't replace a file a reader has open, and a writer only retries for about 0.1 s;
- poll at about 1 Hz or slower;
- on a `PermissionError` or bad JSON, keep the last value and retry on the next tick.

## Failures

The status line never fails. If it can't write (lock timeout, or a reader holding the file), it still prints the known numbers. On any other error it prints `usage --`. Either way it exits 0. The hook prints nothing and always exits 0. Both log failures to `.state/errors.log`, which starts over past 256 KiB. A log line has only the error's type and message, never the input.

## CLI

All as `uv run --project tools/usage --frozen --no-sync usage <command>`.
- `show` prints the state file.
- `health` is setup's check of the install. Exit 1 only when the state file is there and can't be read; with no state file yet it passes and prints a summary line saying so.
- `record` reads at most 64 KiB of JSON on stdin, `{"source": "stream", "windows": {"five_hour": {"utilization": 0.42, "resets_at": <epoch s>}, ...}?, "cost_usd": 0.12?}`. Exit 0 written, 2 bad input (one line on stderr naming the field), 1 on a lock timeout or write error.
- `poll [--force]` runs the `/usage` poll now, unless one started within `poll_minutes` (`--force` ignores that). Exit 0 after a good poll or a skip, 1 on a failed poll or an unwritable state file.
- `check --json [--five-hour-pct N] [--weekly-pct N] [--refresh]` prints `{verdict: go|pause, code: ok|over_limit|unknown|cost, reason, windows (five_hour, seven_day, fable_week), last_reading, cost_today_usd, guard, cli_poll}`. `cli_poll` is `{polled_at, error, error_at, note}`. Limits default to 90 and are 1-100. A window at or over its limit pauses (fresh or not, until it resets). Go needs a fresh reading (any window seen within `fresh_minutes`) and no window at or over its limit; a window the fresh reading doesn't carry doesn't block unless its stored value is over its limit and it hasn't reset. Otherwise it's unknown: pause with words, or with `pause_when_unknown = false` go by today's cost against `daily_cost_usd`. `seen_at` more than 5 minutes ahead of the clock isn't fresh. `--refresh` runs the `/usage` poll first, when a window is over its limit or the newest reading is older than `poll_minutes` (at most one poll per `poll_minutes`). It exits 0 once it has run, 1 when the state file can't be read or updated, and 2 for bad arguments.

## Settings

`tools/usage/usage.toml` (gitignored; copy `usage.example.toml`, or use the console's Usage page > Settings, or `setup config usage`). `[guard]`: `pause_when_unknown` (default true), `daily_cost_usd` (150; 0 = no cost limit), `fresh_minutes` (30). `[poll]`: `poll_minutes` (5, 1-60), `claude_path` ("claude"). A bad value falls back to its default and shows as `guard.settings_problem` in `usage check`.

## Caveats for the display

- **Values go stale.** Nothing writes the file while no session is open, and idle sessions re-send old values, so the display should show the age of each window's `seen_at` (`changed_at` is when the number last moved).
- **The display must check times itself.** It should treat a window whose `resets_at` has passed as unknown, and ignore agents whose `seen_at` is over 2 hours old, because the file is only cleaned up on the next write.
- **Freshness is limited.** The numbers are only as fresh as the newest API response among the open sessions.
- **Only Signal's subagents are counted.** The hooks live in this repo's `.claude/settings.local.json`, so subagents of sessions in other repos aren't counted. For those, put the same hooks in `~/.claude/settings.json` with the absolute python path.

## Check live

`claude -p "/usage"` prints the week lines above (sample: `tests/fixtures/usage-cli-sample.txt`). A stream `rate_limit_event`'s `unifiedWindows` held only `seven_day` (no `five_hour`), so the check treats every window as optional.

Not yet confirmed in a real session:
- **The 5-hour line's wording in `/usage`**, and whether `five_hour` ever arrives in the stream. Until one does, the 5-hour window comes from the status line only.
- **Start and stop ids match.** The hooks docs' examples show different `agent_id`s for `SubagentStart` and `SubagentStop`. If the real ones differ too, no stop removes its start, and every agent stays counted for 2 h.
- **Interrupted agents.** Whether pressing Esc on a subagent, or killing the session, fires `SubagentStop`. If not, those agents stay counted until the 2 h prune.
- **VS Code status line.** The VS Code extension may not run status lines. If not, only terminal sessions update the status line's numbers, though the hooks still count subagents; the poll and stream cover the rest.
- **Worktree sessions.** The hooks use an absolute path, so a session in a git worktree should still count its subagents; confirm one does.

If phantom agents show up, the `subagentStatusLine` setting (see the status line docs) could reconcile the count.

## Layout

`src/usage/`:
- `statusline.py` and `hook.py` are the entry points (their module paths are in users' settings, so they stay put), and `cli.py` is the `usage` command (`show`, `health`, `record`, `poll`, `check`).
- `agents.py` holds the subagent merge rules.
- `readings/` (own README): `rate_limits.py`, `tracks.py` and `cost.py` hold the pure merge rules, `record.py` is `usage record`, `cli_poll.py` runs the `/usage` poll and `usage_text.py` parses it.
- `guard/` (own README): `verdict.py` is `usage check`'s rules and `settings.py` reads `usage.toml`.
- `store.py` holds the locked atomic write.
- `times.py` and `paths.py` hold time helpers and paths, and `error_log.py` is the error log.

## Tests

`uv run --frozen --no-sync pytest` covers the window merge (status line and stream), `usage record`, the check's verdict table, the `/usage` parser (a sample output) and poll (with a fake `claude`), the settings fallbacks, garbage stdin on the status line, the subagent set (start, stop, repeat start, prune), a huge stop input, stale-lock breaking and the bounded lock wait, concurrent writers, and keeping input out of the error log.
