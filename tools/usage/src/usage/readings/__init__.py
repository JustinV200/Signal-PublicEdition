"""Readings: how plan usage and cost get into the state file, and the `/usage` poll.

Public API (import from `usage.readings`, not its modules):
- `merge_rate_limits`, `merge_stream_windows`, `Window`, `read_stored_window`, `current_window`,
  `WINDOW_NAMES`, `STORED_WINDOW_NAMES`, `SOURCE_STATUS_LINE`, `SOURCE_STREAM`, `SOURCE_CLI`:
  the window merge rules.
- `add_cost`, `cost_today`: the per-day cost ledger.
- `run_record`, `record_main`: `usage record`, the stream's way in.
- `run_poll`, `poll_failure_note`: the `claude -p "/usage"` poll.

The poll and record names load on first use: the status line imports this package
on every refresh and mustn't pay for subprocess and the poll.
"""

from importlib import import_module

from usage.readings.cost import add_cost, cost_today
from usage.readings.rate_limits import merge_rate_limits, merge_stream_windows
from usage.readings.tracks import (
    SOURCE_CLI,
    SOURCE_STATUS_LINE,
    SOURCE_STREAM,
    STORED_WINDOW_NAMES,
    WINDOW_NAMES,
    Window,
    current_window,
    read_stored_window,
)

# Public name -> (module, attribute), imported on first access.
_LAZY = {
    "run_poll": ("usage.readings.cli_poll", "run_poll"),
    "poll_failure_note": ("usage.readings.cli_poll", "poll_failure_note"),
    "run_record": ("usage.readings.record", "run_record"),
    "record_main": ("usage.readings.record", "main"),
}

__all__ = [
    "SOURCE_CLI",
    "SOURCE_STATUS_LINE",
    "SOURCE_STREAM",
    "STORED_WINDOW_NAMES",
    "WINDOW_NAMES",
    "Window",
    "add_cost",
    "cost_today",
    "current_window",
    "merge_rate_limits",
    "merge_stream_windows",
    "read_stored_window",
    *_LAZY,
]


def __getattr__(name: str):
    """Load a lazy public name from its module on first use."""
    if name not in _LAZY:
        raise AttributeError(f"module 'usage.readings' has no attribute {name!r}")
    module, attribute = _LAZY[name]
    return getattr(import_module(module), attribute)
