# trading_desk.daemon.scheduled

The daemon's two calendar-driven timers, split out of `loops.py` (which passed 300 lines). A subpackage because `daemon/` already holds 10 source files.

- `timers.py`: `schedule_loop` (pre-market and EOD decision runs) and `research_loop`; each waits for its next slot under the current market calendar.
- `naps.py`: `nap` and `nap_until` (naps of at most 60 s, slot re-asked each time, reports whether the PC slept).
- `runs.py`: `handle_run(desk, when, trigger, now, slept, *, cadences, is_paused)` (run or skip a due run, then the daily summaries; takes the effective `cadences` as a parameter, so a moved EOD time moves the summary too), `text_skipped`, `summary_safely`.

Depends on `trading_desk.timers`, `daemon.cycles`, `daemon.schedule`, `daemon.market_calendar` and `daemon.summary`.

Lateness rule: a run more than 30 min late is skipped if the PC slept or it is the pre-market run; a late EOD run with no sleep (the calendar moved its slot) still runs. Only a skip after a sleep texts "PC asleep"; others say "late".

Overrides: `timers.py` re-reads `.state/timers.json` (`TIMERS_DIR`, written by `trading-desk schedules`) at every nap and slot. A moved time is the slot at once (within a minute); a paused timer's slot is skipped with an INFO log line (`skipped the <trigger> run due <when>: paused`) and no skipped text, and a paused EOD still sends the daily summaries. A timer's slots before the time `set` moved it (`set_at`) are dropped with a warning, so a time moved to earlier than now doesn't fire the same day; other timers' slots are untouched, and a `set_at` in the future is ignored. A file that can't be read is logged once and config.toml's times are used.
