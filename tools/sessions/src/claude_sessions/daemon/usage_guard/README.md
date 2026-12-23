# daemon/usage_guard

Spec 7.1: when the usage tool says pause, new managers are refused and main is warned. Running agents are never touched. A daemon whose adapter spends no usage (`spends_usage = False`, only the stub agent's) skips the guard, rooms' check included.

- `check.py`: `check_usage(limits, run)` runs `usage check --json --refresh --five-hour-pct N --weekly-pct N` (through `daemon.usage_report.run_usage_command`; the usage tool is never imported) and returns a `UsageVerdict(is_pause, code, reason, windows)`; `usage_limits(settings, cap)` gives the limits, where the owner's cap replaces both. The tool owns the rules: freshness, cost pacing when there is no fresh reading, and polling `claude /usage` when stale. When the tool can't run (no uv, non-zero exit, bad JSON, an unknown verdict, or no answer within 25 s, under the IPC client's 30 s reply timeout; the usage process keeps polling, so a retry finds a fresh reading) it returns a pause with code `unavailable` and words naming the reason, `force=true` and `setup run usage`: the guard fails closed, like the scheduler's.
- `enforce.py`: `enforce_usage_guard(manager, settings, model=None, verdict=None)` (a cap of "none" in Settings > Models lets everything through; `verdict` is the answer the model pick already got) asks the adapter for that model whether it spends usage (the router's `adapter_for`; any other adapter is asked itself), and raises `SessionError` with the tool's reason when it says pause, after queueing a warning to main (skipped with a log when main isn't running). Called by the `create_manager` op (unless `force=true` is passed, which skips the whole check: the override) and by `RoomRequests.start`.

`guard_verdict(settings, verdict=None)` is the verdict under the owner's cap (None for "no cap"); `enforce.py` and `daemon/rooms/usage.py` both go through it.

A start no answer can refuse (`force=true`, or "no cap") still reads usage for the model pick (`models/picks/pick_inputs.read_usage`), but waits at most 5 s for it: then usage counts as unknown and the start goes on, so a slow tool can't push `create_manager` past the client's 30 s reply limit. The read carries on in the background.

Limits come from `Settings` (`usage_five_hour_pct`, `usage_weekly_pct`, both 90), overridable with `SESSIONS_USAGE_FIVE_HOUR_PCT` and `SESSIONS_USAGE_WEEKLY_PCT`.

Depends on: `config`, `daemon.session` (`SessionError`), `daemon.usage_report`, `models`, `roles`.
