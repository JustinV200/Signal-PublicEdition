"""The run history log: each run's time, trigger, result and reason.

Public API: append_run, event_part, read_runs, trim_history, DEFAULT_READ_LIMIT.
Depends on: config, store (file lock and atomic write).
"""

from signal_scheduler.history.log import (
    DEFAULT_READ_LIMIT,
    append_run,
    event_part,
    read_runs,
    trim_history,
)

__all__ = ["DEFAULT_READ_LIMIT", "append_run", "event_part", "read_runs", "trim_history"]
