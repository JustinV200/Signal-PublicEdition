"""The merge op: fold two or more open waits that ask for the same thing into one new wait.

The sources close as `duplicate` under the op, and `brief revert <op>` reopens them and
closes the merged wait (ops.revert_op finds it by its brief:merge:<op>:<n> key). The merged
wait is a new entry, not an edit of a survivor, so a revert never has to restore old content.
"""

from dataclasses import dataclass
from datetime import datetime

from signal_brief.log import (
    MAX_DETAIL_CHARS,
    PRIORITIES,
    Entry,
    LineState,
    NewEntry,
    append_lines_locked,
    append_locked,
    current_entries,
    find_entry,
    new_op_id,
    validate_new_entry,
)
from signal_brief.paths import BriefPaths
from signal_brief.store import BriefLogError, state_lock
from signal_brief.text import ERROR_QUOTE_CHARS
from signal_brief.upkeep.ops import MERGE_KEY_PREFIX, OpResult

MAX_MERGE_REFS = 10
MERGED_SOURCE = "brief"


@dataclass(frozen=True)
class MergeGroup:
    """Refs to fold into one wait, and the ref whose title the merged wait takes."""

    refs: tuple[str, ...]
    title_from: str


def merged_content(members: list[Entry], title_from: Entry, key: str, op: str) -> NewEntry:
    """The merged wait (pure). Members are open waits, oldest first."""
    families = {m.content.family for m in members}
    detail = (
        f"Merged {', '.join(m.ref for m in members)} ({op}); brief revert {op} splits them again."
    )
    if title_from.content.detail:
        detail += f"\n{title_from.content.detail}"
    return NewEntry(
        kind="waiting",
        title=title_from.content.title,
        key=key,
        detail=detail[:MAX_DETAIL_CHARS],
        priority=min((m.content.priority for m in members), key=PRIORITIES.index),
        untrusted=any(m.content.untrusted for m in members),
        source=MERGED_SOURCE,
        # One shared family carries over; mixed or none means none.
        family=families.pop() if len(families) == 1 else "",
    )


def write_merge_locked(
    paths: BriefPaths, members: list[Entry], title_from: Entry, key: str, op: str, now: datetime
) -> Entry:
    """Append the merged wait (open, carrying `op`) for a caller holding the lock.

    Validates it first, so a bad one writes nothing. Doesn't close the members.

    Raises:
        ValueError: The merged wait breaks an entry rule.
        BriefLogError: The log couldn't be written.
    """
    new = merged_content(members, title_from, key, op)
    validate_new_entry(new)
    return append_locked(paths, new, now, LineState(False, "", op))


def merge_entries(
    paths: BriefPaths, refs: list[str], title_from: str | None, now: datetime
) -> OpResult:
    """Merge open waits into one, under one new op id.

    Args:
        paths: The state files.
        refs: 2 to MAX_MERGE_REFS refs or keys (find_entry rules).
        title_from: The ref whose title the merged wait takes; None means the newest member.
        now: The time of the new lines (aware).

    Returns:
        OpResult(op, (merged, *closed sources), ()).

    Raises:
        ValueError: fewer than 2 distinct entries, more than MAX_MERGE_REFS, a ref not found,
            a member that isn't an open wait, or title_from not among them. Nothing is written.
        BriefLogError: the lock or a write failed (after the merged wait is written, the
            message names the op so `brief revert <op>` can clean up, like cleanup's).
    """
    op = new_op_id()
    with state_lock(paths):
        members, title_entry = _members(current_entries(paths), refs, title_from)
        key = f"{MERGE_KEY_PREFIX}{op}:1"
        merged = write_merge_locked(paths, members, title_entry, key, op, now)
        try:
            closed = append_lines_locked(
                paths, [(m, LineState(True, "duplicate", op)) for m in members], now
            )
        except BriefLogError as error:
            # Merged first, closes second: nothing is lost, but a duplicate is visible.
            raise BriefLogError(
                f"{error}; the merge {op} was written in part, undo it with brief revert {op}"
            ) from error
    return OpResult(op, (merged, *closed), ())


def _members(
    entries: list[Entry], refs: list[str], title_from: str | None
) -> tuple[list[Entry], Entry]:
    """The distinct open waits `refs` name (oldest first) and the one that gives the title."""
    found: dict[str, Entry] = {}
    for ref in refs:
        entry = find_entry(entries, ref)
        if entry is None:
            raise ValueError(f"no brief entry {ref[:ERROR_QUOTE_CHARS]!r}")
        if not entry.is_open_wait:
            raise ValueError(f"{entry.ref} isn't an open wait, so it can't be merged")
        found[entry.key] = entry
    if len(found) < 2:
        raise ValueError("a merge needs at least 2 different waits")
    if len(found) > MAX_MERGE_REFS:
        raise ValueError(f"a merge takes at most {MAX_MERGE_REFS} waits")
    members = sorted(found.values(), key=lambda e: e.seq)
    if title_from is None:
        return members, members[-1]
    chosen = find_entry(members, title_from)
    if chosen is None:
        raise ValueError(f"title_from {title_from[:ERROR_QUOTE_CHARS]!r} isn't one of the waits")
    return members, chosen
