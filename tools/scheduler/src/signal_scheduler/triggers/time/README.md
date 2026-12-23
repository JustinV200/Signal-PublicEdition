# triggers/time

The time trigger: once, every N minutes or hours, daily, chosen weekdays, monthly, or a 5-field cron. Calendar schedules keep their wall-clock time across DST; "every" repeats keep real elapsed time.

- **API:** `KINDS` (found by `triggers/` discovery), `describe`, `next_runs`, `validate_time`, `say_moment`.
- **Files:** `cron.py` (parser), `cron_gaps.py` (closest two runs, for the minimum interval), `recurrence.py` (next runs), `describe.py` (words), `schema.py` (validation), `wallclock.py` (local time helpers).
- **Depends on:** `checks`, `triggers.kind`.
