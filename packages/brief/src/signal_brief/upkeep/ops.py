"""Undoable ops on existing entries: close, mark stale, snooze, reopen, revert a batch.

Each op takes the state lock once and writes all its lines in one append
(append_lines_locked), under one op id so `revert_op` can undo the batch.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime

from signal_brief.log import (
    CLOSE_REASONS,
    OP_PATTERN,
    OPEN,
    STALE_REASON,
    Entry,
    LineState,
    append_lines_locked,
    current_entries,
    find_entry,
    new_op_id,
)
from signal_brief.paths import BriefPaths
from signal_brief.store import state_lock
from signal_brief.text import ERROR_QUOTE_CHARS
from signal_brief.upkeep.snooze import MAX_SNOOZE

# Every entry a merge creates is keyed brief:merge:<op>:<n>, so revert_op can find and close it.
MERGE_KEY_PREFIX = "brief:merge:"


@dataclass(frozen=True)
class OpResult:
    """What an op did.

    Attributes:
        op: The batch's id (the one reverted, for revert_op).
        changed: The new lines written.
        skipped: The refs given that weren't found or didn't apply.
    """

    op: str
    changed: tuple[Entry, ...]
    skipped: tuple[str, ...]


def close_entries(paths: BriefPaths, refs: list[str], reason: str, now: datetime) -> OpResult:
    """Close entries that aren't resolved yet, with `reason` and one new op id.

    Raises:
        ValueError: `reason` isn't one of CLOSE_REASONS.
        BriefLogError: The lock timed out, or the log couldn't be written.
    """
    if reason not in CLOSE_REASONS:
        raise ValueError(f"reason must be one of {', '.join(CLOSE_REASONS)}")
    return _apply(
        paths, refs, now, lambda e: not e.resolved, lambda op: LineState(True, reason, op)
    )


def mark_stale(paths: BriefPaths, refs: list[str], now: datetime) -> OpResult:
    """Mark open waits stale by hand (not already marked), with one new op id.

    Raises:
        BriefLogError: The lock timed out, or the log couldn't be written.
    """
    return _apply(
        paths,
        refs,
        now,
        lambda e: e.is_open_wait and e.reason != STALE_REASON,
        lambda op: LineState(False, STALE_REASON, op),
    )


def snooze_entries(paths: BriefPaths, refs: list[str], until: datetime, now: datetime) -> OpResult:
    """Snooze open waits until `until` (one op id), taking them out of the counts.

    A snooze clears an explicit stale mark, and its line resets the wait's age.

    Raises:
        ValueError: `until` is in the past or more than 30 days ahead.
        BriefLogError: The lock timed out, or the log couldn't be written.
    """
    if until <= now or until - now > MAX_SNOOZE:
        raise ValueError(f"snooze must end within the next {MAX_SNOOZE.days} days")
    return _apply(
        paths,
        refs,
        now,
        lambda e: e.is_open_wait,
        lambda op: LineState(False, "", op, until),
    )


def reopen_entry(paths: BriefPaths, ref: str, now: datetime) -> Entry:
    """Reopen a resolved or stale-marked entry. It counts as touched (`at` = now) and, with
    a new seq, shows as unseen again.

    Raises:
        ValueError: No such entry, or it isn't resolved or stale-marked.
        BriefLogError: The lock timed out, or the log couldn't be written.
    """
    with state_lock(paths):
        entry = find_entry(current_entries(paths), ref)
        if entry is None or not _is_reopenable(entry):
            raise ValueError(f"nothing to reopen at {ref[:ERROR_QUOTE_CHARS]!r}")
        return append_lines_locked(paths, [(entry, OPEN)], now)[0]


def revert_op(paths: BriefPaths, op: str, now: datetime) -> OpResult:
    """Reopen every entry whose current line still carries `op` (and is closed or stale).

    A wait that merge created under `op` is closed as a duplicate, so the sources and
    the merge undo together. An entry touched since (its line has another op, or none)
    isn't changed, and one compaction has dropped (closed, seen, over 30 days old) is
    gone: a merged wait compaction dropped can't be found, so its sources just reopen.

    The reopen lines carry no op, so undoing a revert isn't supported (shortcut).

    Raises:
        ValueError: `op` isn't an op id, or a wait merged under `op` was changed since
            (nothing is written; reopen its sources one by one).
        BriefLogError: The lock timed out, or the log couldn't be written.
    """
    if not OP_PATTERN.fullmatch(op):
        raise ValueError(f"bad op id {op[:ERROR_QUOTE_CHARS]!r}")
    with state_lock(paths):
        current = current_entries(paths)
        merged = [e for e in current if e.key.startswith(f"{MERGE_KEY_PREFIX}{op}:")]
        for entry in merged:
            if entry.resolved and not entry.op:
                raise ValueError(f"{op} was already undone")
            if entry.resolved or entry.op != op:
                raise ValueError(
                    f"{entry.ref} was changed since {op}, so the merge can't be undone as a "
                    f"batch; reopen its sources with brief reopen <ref>"
                )
        changes = [(_unanswered(e), OPEN) for e in current if e.op == op and _is_reopenable(e)]
        changes += [(e, LineState(True, "duplicate", "")) for e in merged]
        written = append_lines_locked(paths, changes, now)
    return OpResult(op, tuple(written), ())


def _unanswered(entry: Entry) -> Entry:
    """The entry without the owner's answer: reopening an answered wait takes the answer back."""
    return (
        replace(entry, content=replace(entry.content, answer="")) if entry.content.answer else entry
    )


def _is_reopenable(entry: Entry) -> bool:
    """Closed, stale-marked or snoozed: the states a reopen or a revert undoes."""
    return entry.resolved or entry.reason == STALE_REASON or entry.snoozed_until is not None


def _apply(
    paths: BriefPaths,
    refs: list[str],
    now: datetime,
    applies: Callable[[Entry], bool],
    state_for: Callable[[str], LineState],
) -> OpResult:
    """Give every found entry that `applies` the state for one new op."""
    op = new_op_id()
    with state_lock(paths):
        entries = current_entries(paths)
        found = {ref: find_entry(entries, ref) for ref in refs}
        todo = {e.key: e for e in found.values() if e is not None and applies(e)}
        skipped = tuple(ref for ref, e in found.items() if e is None or not applies(e))
        written = append_lines_locked(paths, [(e, state_for(op)) for e in todo.values()], now)
    return OpResult(op, tuple(written), skipped)
