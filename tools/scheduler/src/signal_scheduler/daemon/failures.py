"""A schedule that keeps failing reaches the brief, once until it succeeds again.

The executor calls note_end for every real end of a saved item's run. The count lives in
RunState, so it survives a restart.
"""

from signal_scheduler.client import ToolRunner
from signal_scheduler.daemon.run_state import RunState
from signal_scheduler.notify import send_notice

FAILURES_BEFORE_HEADS_UP = 3


def note_end(state: RunState, item: dict, outcome: tuple[str, str], run_tool: ToolRunner) -> None:
    """Count this run's end and, at FAILURES_BEFORE_HEADS_UP failures in a row, log a brief
    heads-up. A heads-up the brief didn't take is tried again at the next failure.

    Args:
        state: The daemon's run memory (the caller saves it).
        item: The saved item whose run ended.
        outcome: ("ran" or "failed", words).
        run_tool: Runs the brief's CLI.
    """
    result, words = outcome
    count = state.record_end(item["id"], result == "ran")
    if count < FAILURES_BEFORE_HEADS_UP or state.is_failure_told(item["id"]):
        return
    name = item.get("name") or item["id"]
    text = f'Schedule "{name}" failed {count} times in a row.\nLast error: {words}'
    if send_notice(["brief"], text, run_tool)[0].is_delivered:
        state.set_failure_told(item["id"])
