"""Public API of claude_sessions.processes: keeping hold of the processes agents start."""

from claude_sessions.processes.job_api import BREAKAWAY_OK, KILL_ON_JOB_CLOSE, JobObject
from claude_sessions.processes.marked import (
    RUN_MARKER_ENV,
    kill_marked,
    marked_processes,
    stop_command,
)

__all__ = [
    "BREAKAWAY_OK",
    "KILL_ON_JOB_CLOSE",
    "RUN_MARKER_ENV",
    "JobObject",
    "kill_marked",
    "marked_processes",
    "stop_command",
]
