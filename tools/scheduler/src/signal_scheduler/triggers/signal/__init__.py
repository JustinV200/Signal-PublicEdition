"""Signal's own event triggers: agents finishing or needing approval, usage near the limit,
a tool going down, and another schedule finishing or failing (chaining).

Agent events arrive from the sessions daemon's stream (follow_sessions, which the daemon
runs on a thread); chain events come from the scheduler's own runs; usage and tool health
are polled. Public API: KINDS (found by triggers/ discovery), follow_sessions,
AgentWatcher, describe_named, find_loop, self_feeding_error.
Depends on: checks, client, config, guards (the usage reader), triggers.
"""

from signal_scheduler.triggers.signal import agents, chain, tool_down, usage
from signal_scheduler.triggers.signal.agents import self_feeding_error
from signal_scheduler.triggers.signal.chain import describe_named, find_loop
from signal_scheduler.triggers.signal.sessions_feed import AgentWatcher, follow_sessions

KINDS = {**agents.KINDS, **chain.KINDS, **usage.KINDS, **tool_down.KINDS}

__all__ = [
    "KINDS",
    "AgentWatcher",
    "describe_named",
    "find_loop",
    "follow_sessions",
    "self_feeding_error",
]
