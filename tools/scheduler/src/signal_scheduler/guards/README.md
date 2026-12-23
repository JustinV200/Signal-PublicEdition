# guards

The checks every run passes before its action runs (spec 7.18). A failed check is a skip, logged in history with its reason in words.

- `find_skip_reason(GuardInput(item, counts, facts, now, settings)) -> str | None`, checked in this order (`rules.py`):
  1. limits: the end date has passed, or the item has run its `max_runs` times
  2. the item's `max_runs_per_hour`
  3. the global cap (`[limits] global_runs_per_hour`, default 30), test runs included
  4. the cooldown since its last run
  5. `conditions.between` (a window may cross midnight)
  6. sleep and away: `only_when_not_sleeping`, `pause_during_sleep`, `only_when_away`, `pause_during_away`
  7. usage: a run that would start agent work (`AGENT_WORK_ACTIONS`: prompt to main, start a manager, run a skill, message an agent, and a notify with `hand_to_main`) is skipped, with the usage tool's words, when `usage check --json --refresh` (limits from `[usage]`, default 90%) says pause or unknown. If the usage tool can't be asked (missing, failing, no JSON) that counts as unknown, so agent runs fail closed; other runs are unaffected
- `usage_windows(run_tool, now)` (`usage.py`): each current plan window's `(used_pct, resets_at)` by key, stale and malformed ones left out, raising `UsageUnreadable` when `usage show` gives nothing to read (the trigger keeps its memory); only the usage trigger (`triggers/signal/`) reads it now. `WINDOWS` names them.
- `RunCounts`: the daemon's memory of past runs (this item's and every item's in the last hour, its last run, its total).
- `Facts(run_tool, settings, now)`: sleep from `sleepmode status --json`, away mode from `brief away status --json`, usage from `usage check --json --refresh`, each asked at most once per tick and only when a check needs it. If sleepmode or the brief can't answer, the runs that depend on them are skipped with that reason. The usage guard fails closed for agent runs when the usage tool can't answer, like the sessions daemon's.

Depends on: `config`, `client`.
