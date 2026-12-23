"""The time trigger: once, every N minutes or hours, daily, chosen weekdays, monthly, or cron.

Public API: KINDS (found by triggers/ discovery), plus describe, next_runs, validate_time
and say_moment (a run time in words) for direct use.
"""

from signal_scheduler.triggers.kind import TriggerKind
from signal_scheduler.triggers.time.describe import describe
from signal_scheduler.triggers.time.recurrence import next_runs, pin_start
from signal_scheduler.triggers.time.schema import validate_time
from signal_scheduler.triggers.time.wallclock import say_moment

KINDS = {
    "time": TriggerKind(
        name="time",
        validate=validate_time,
        describe=describe,
        next_runs=next_runs,
        prepare_to_save=pin_start,
    ),
}

__all__ = ["KINDS", "describe", "next_runs", "say_moment", "validate_time"]
