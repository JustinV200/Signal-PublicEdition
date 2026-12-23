# trading_desk.timers

The owner's overrides of the daemon's three timers (`premarket`, `eod`, `research`): pause one, or move its time. They live in `.state/timers.json`, not in `config.toml` (which holds the defaults). The CLI writes the file (`trading-desk schedules pause|resume|set`) and the daemon's timers (`daemon/scheduled/`) read it at every slot.

## Public API

- `load_overrides(state_dir) -> Overrides` (missing file: none; raises `TimersFileError` naming the file when it can't be read) and `save_override(state_dir, timer_id, TimerOverride) -> Overrides` (atomic write).
- `effective_cadences(cadences, overrides)`, `effective_research_time(research, overrides)`: config's times with overrides on top.
- `order_error(timer_id, times, research_on)`: the refusal words when research < pre-market < end-of-day would break, else None.
- `TIMER_IDS`, `TIMER_NAMES`, `TIMERS_FILE_NAME`, `TimerOverride`, `Overrides`, `TimersFileError`.

File shape: `{"version": 1, "timers": {"premarket": {"paused": false, "time": "08:45", "set_at": "<ISO with offset>"}}}`; a null `time` keeps the config's, and `set_at` (null until `set` is used) is when the time was moved. A time must be exactly `HH:MM` (`CLOCK_SHAPE`).

## Files

`store.py` (file read and write), `effective.py` (effective times, order rule).

## Depends on

`trading_desk.config` only (`Cadences`, `Research`, `check_clock`).
