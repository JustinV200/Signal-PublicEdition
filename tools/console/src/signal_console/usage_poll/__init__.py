"""Public API of signal_console.usage_poll: the console's background `usage poll` timer.

`run_usage_poller` runs tools/usage's `usage poll` about every 5 minutes at low priority,
so usage readings stay fresh with no agent running. `poll_once` is one such run.
"""

from signal_console.usage_poll.poller import POLL_EVERY_S, poll_once, run_usage_poller

__all__ = ["POLL_EVERY_S", "poll_once", "run_usage_poller"]
