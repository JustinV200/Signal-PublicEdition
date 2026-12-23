"""Public API of trading_desk.daemon.scheduled: the schedule and research timers.

`schedule_loop` / `research_loop` run until the stop event is set (see loops.run_loops);
`nap` is the stop-aware sleep every daemon timer uses; `summary_safely` sends one book's
daily summary, logging a failure instead of raising.
"""

from trading_desk.daemon.scheduled.naps import nap
from trading_desk.daemon.scheduled.runs import summary_safely
from trading_desk.daemon.scheduled.timers import research_loop, schedule_loop

__all__ = ["nap", "research_loop", "schedule_loop", "summary_safely"]
