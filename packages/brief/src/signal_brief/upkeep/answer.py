"""answer_entry: record the owner's answer on an open wait and close it as answered.

The write happens under the state lock after the checks, so a second answer (the phone,
a double click) finds the wait already closed and fails instead of answering twice.
"""

from dataclasses import replace
from datetime import datetime

from signal_brief.log import (
    ANSWERED_REASON,
    Entry,
    LineState,
    append_locked,
    check_answer,
    current_entries,
    find_entry,
    new_op_id,
)
from signal_brief.paths import BriefPaths
from signal_brief.store import state_lock
from signal_brief.text import ERROR_QUOTE_CHARS


def answer_entry(paths: BriefPaths, ref: str, value: object, now: datetime) -> Entry:
    """Record the owner's answer on an open wait that asks for one, closing it as answered.

    Args:
        paths: The state files.
        ref: The wait's ref (or key).
        value: The answer as sent; checked against the wait's ask.
        now: The time of the answer (aware).

    Returns:
        The closed entry, with the stored answer in `content.answer`.

    Raises:
        ValueError: No entry with that ref, it isn't an open wait ("W12 is already
            closed"), it has no ask ("W12 doesn't take an answer; mark it done instead"),
            or the answer doesn't fit its ask (check_answer's words).
        BriefLogError: The lock timed out, or the log couldn't be written.
    """
    with state_lock(paths):
        entry = find_entry(current_entries(paths), ref)
        if entry is None:
            raise ValueError(f"no brief entry {ref[:ERROR_QUOTE_CHARS]!r}")
        if not entry.is_open_wait:
            raise ValueError(f"{entry.ref} is already closed")
        if entry.content.ask is None:
            raise ValueError(f"{entry.ref} doesn't take an answer; mark it done instead")
        checked = check_answer(entry.content.ask, value)
        content = replace(entry.content, answer=checked)
        return append_locked(paths, content, now, LineState(True, ANSWERED_REASON, new_op_id()))
