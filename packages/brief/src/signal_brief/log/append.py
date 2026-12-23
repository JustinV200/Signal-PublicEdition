"""Append to the event log under its lock: number the line, give it a ref, fold unchanged ones.

Under the lock each line takes the next seq from counters.json, and a key's first
line takes its kind's letter and that letter's next count. Later lines for the key
copy its ref, since compaction keeps only the last. A line whose digest matches
its key's current one isn't rewritten, so a producer re-logging the same thing
doesn't make it new again. A batch of changes to existing keys (close, stale,
reopen) is one counters write and one append, so it lands whole or not at all.
"""

import logging
from dataclasses import replace
from datetime import datetime

from signal_brief.log.close import supersede_changes
from signal_brief.log.compact import maybe_compact_locked
from signal_brief.log.counters import Counters, read_counters, write_counters
from signal_brief.log.entry import (
    KIND_LETTERS,
    OPEN,
    Entry,
    LineState,
    NewEntry,
    entry_digest,
    new_op_id,
)
from signal_brief.log.read import current_entries, find_entry, fold, read_log
from signal_brief.log.validate import validate_new_entry
from signal_brief.paths import BriefPaths
from signal_brief.store import BriefLogError, state_lock
from signal_brief.text import ERROR_QUOTE_CHARS

log = logging.getLogger(__name__)


def append_entry(paths: BriefPaths, new: NewEntry, now: datetime) -> Entry:
    """Validate `new` and log it; a wait with a family closes older open waits in it.

    Args:
        paths: The state files.
        new: What to log.
        now: The time it's logged (aware).

    Returns:
        The entry as logged, or the key's current entry if nothing changed.

    Raises:
        ValueError: `new` breaks a rule (signal_brief.log.validate).
        BriefLogError: The lock timed out, or the log couldn't be written.
    """
    validate_new_entry(new)
    with state_lock(paths):
        entry = append_locked(paths, new, now)
        # An unchanged re-log supersedes nothing new: only entries older than it close.
        if new.kind == "waiting" and new.family:
            changes = supersede_changes(current_entries(paths), entry)
            if changes:
                append_lines_locked(paths, changes, now)
        return entry


def resolve_entry(paths: BriefPaths, key_or_ref: str, now: datetime) -> Entry:
    """Mark a key resolved (an open wait leaves the brief), by its ref or key.

    Raises:
        ValueError: No entry has that ref or key.
        BriefLogError: The lock timed out, or the log couldn't be written.
    """
    with state_lock(paths):
        entry = find_entry(list(fold(read_log(paths.events)).values()), key_or_ref)
        if entry is None:
            raise ValueError(f"no brief entry {key_or_ref[:ERROR_QUOTE_CHARS]!r}")
        # An op id makes a manual resolve undoable like any other close.
        return append_locked(paths, entry.content, now, LineState(True, "resolved", new_op_id()))


def append_locked(
    paths: BriefPaths, new: NewEntry, now: datetime, state: LineState = OPEN
) -> Entry:
    """append_entry's work, for a caller already holding the lock (no validation).

    Never supersedes a family, so away and reopen can log without closing others.

    Raises:
        BriefLogError: The log or counters couldn't be read or written.
    """
    logged = read_log(paths.events)
    previous = fold(logged).get(new.key) if new.key else None
    digest = entry_digest(new, state.resolved, state.reason, state.snoozed_until)
    if previous is not None and previous.digest == digest:
        return previous
    # An unchanged re-log (a recurring logger) must not wake a snoozed wait; a changed one does.
    if _keeps_snooze(previous, new, state):
        return previous
    counters = _caught_up(read_counters(paths), logged)
    counters.seq += 1
    content = new if new.key else replace(new, key=f"auto:{counters.seq}")
    ref = previous.ref if previous else _next_ref(counters, new.kind)
    entry = Entry(
        counters.seq,
        ref,
        now,
        content,
        state.resolved,
        digest,
        state.reason,
        state.op,
        state.snoozed_until,
    )
    _commit_locked(paths, counters, [entry], now)
    return entry


def append_lines_locked(
    paths: BriefPaths, changes: list[tuple[Entry, LineState]], now: datetime
) -> list[Entry]:
    """New states for existing entries, written as one batch (the caller holds the lock).

    Each change keeps its entry's ref, key and content and takes the next seq; one
    whose digest equals the key's current one is skipped.

    Args:
        paths: The state files.
        changes: Each existing entry and the state to give it.
        now: The time of the lines.

    Returns:
        The entries written (fewer than `changes` if some were already so).

    Raises:
        BriefLogError: The log or counters couldn't be read or written.
    """
    logged = read_log(paths.events)
    current = fold(logged)
    counters = _caught_up(read_counters(paths), logged)
    written: list[Entry] = []
    for entry, state in changes:
        digest = entry_digest(entry.content, state.resolved, state.reason, state.snoozed_until)
        if current[entry.key].digest == digest:
            continue
        counters.seq += 1
        written.append(
            Entry(
                counters.seq,
                entry.ref,
                now,
                entry.content,
                state.resolved,
                digest,
                state.reason,
                state.op,
                state.snoozed_until,
            )
        )
    if written:
        _commit_locked(paths, counters, written, now)
    return written


def _commit_locked(
    paths: BriefPaths, counters: Counters, entries: list[Entry], now: datetime
) -> None:
    """Write the counters, append every line in one write, then compact if due."""
    # Counters first: a failed line write then leaves a gap, never a reused seq.
    write_counters(paths, counters)
    _append_text(paths, "".join(f"{entry.to_line()}\n" for entry in entries))
    try:
        maybe_compact_locked(paths, counters, now)
    except BriefLogError as error:
        # The lines are already logged; compaction just runs again on a later append.
        log.warning("log compaction failed, retried on the next append: %s", error)


def _keeps_snooze(previous: Entry | None, new: NewEntry, state: LineState) -> bool:
    """Whether `new` is the same open wait as `previous`, which is snoozed."""
    return (
        previous is not None
        and previous.snoozed_until is not None
        and state == OPEN
        and previous.content == new
    )


def _next_ref(counters: Counters, kind: str) -> str:
    letter = KIND_LETTERS[kind]
    counters.refs[letter] = counters.refs.get(letter, 0) + 1
    return f"{letter}{counters.refs[letter]}"


def _caught_up(counters: Counters, logged: list[Entry]) -> Counters:
    """Counters never behind the log, in case counters.json was lost or hand-edited.

    Without this a lost file would restart the counts and hand out a ref that
    already names something.
    """
    for entry in logged:
        counters.seq = max(counters.seq, entry.seq)
        letter, count = entry.ref[:1], entry.ref[1:]
        if count.isdigit():
            counters.refs[letter] = max(counters.refs.get(letter, 0), int(count))
    return counters


def _append_text(paths: BriefPaths, text: str) -> None:
    try:
        with paths.events.open("a", encoding="utf-8", newline="\n") as log_file:
            log_file.write(text)
    except OSError as error:
        raise BriefLogError(f"can't append to {paths.events.name}: {error}") from error
