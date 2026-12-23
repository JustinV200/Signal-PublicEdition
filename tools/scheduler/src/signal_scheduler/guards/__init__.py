"""The guards every run passes: caps, cooldown, conditions, sleep and away, and usage.

Public API: find_skip_reason(GuardInput), finished_reason(GuardInput),
limits_reason(item, total_runs, now), GuardInput,
RunCounts, Facts, FactError, AGENT_WORK_ACTIONS, WINDOWS, UsageUnreadable and
usage_windows(run_tool, now) (each current plan window's use, for the usage trigger), and the
model ceiling's cap_model(asked, ceiling_file), ceiling_file_for(path) and Capped
(model_ceiling.py, a copy of agentguard's).
Depends on: config, client (other tools' CLIs, for sleep, away and usage).
"""

from signal_scheduler.guards.facts import FactError, Facts
from signal_scheduler.guards.model_ceiling import Capped, cap_model, ceiling_file_for
from signal_scheduler.guards.rules import (
    AGENT_WORK_ACTIONS,
    GuardInput,
    RunCounts,
    find_skip_reason,
    finished_reason,
    limits_reason,
)
from signal_scheduler.guards.usage import WINDOWS, UsageUnreadable, usage_windows

__all__ = [
    "AGENT_WORK_ACTIONS",
    "Capped",
    "FactError",
    "Facts",
    "GuardInput",
    "RunCounts",
    "WINDOWS",
    "UsageUnreadable",
    "cap_model",
    "ceiling_file_for",
    "find_skip_reason",
    "finished_reason",
    "limits_reason",
    "usage_windows",
]
