"""The one-time cleanup: close old recurring waits, keeping each family's newest.

Open waits are grouped by their family, or by an inferred legacy family when they
have none; in a group of two or more the newest stays and the rest are closed as
superseded under one op. A dry run writes nothing. Applied, it also logs one
decision whose undo reverts the batch. Age-out writes nothing (stale is derived
from age), so there is nothing of it to undo. Output holds refs and family keys
only; legacy families are hashes, so no title text is printed.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from signal_brief.log import (
    Entry,
    LineState,
    NewEntry,
    UndoAction,
    append_lines_locked,
    append_locked,
    current_entries,
    new_op_id,
    validate_new_entry,
)
from signal_brief.paths import BriefPaths
from signal_brief.store import BriefLogError, state_lock
from signal_brief.upkeep.config import stale_after
from signal_brief.upkeep.legacy import legacy_family
from signal_brief.upkeep.stale import is_stale


@dataclass(frozen=True)
class CleanupGroup:
    """One family: the ref kept (newest) and the refs closed (oldest first)."""

    family: str
    kept: str
    closed: tuple[str, ...]


@dataclass(frozen=True)
class CleanupReport:
    """What a cleanup would do or did.

    Attributes:
        needs_you_before: Open, non-stale waits now.
        needs_you_after: The same once the groups' closed waits are gone.
        superseded: How many waits close.
        stale_after: Stale waits left (derived from age, nothing written).
        groups: The families with something to close, largest first.
        op: The batch id when applied, else "".
        decision_ref: The logged decision's ref when applied, else "".
    """

    needs_you_before: int
    needs_you_after: int
    superseded: int
    stale_after: int
    groups: tuple[CleanupGroup, ...]
    op: str = ""
    decision_ref: str = ""


def plan_cleanup(entries: list[Entry]) -> tuple[tuple[CleanupGroup, ...], list[Entry]]:
    """The groups to close, and the entries they close (pure).

    Explicit and legacy families never mix. Each group of two or more keeps its
    highest seq; groups are sorted by closed count, largest first.
    """
    families: dict[str, list[Entry]] = defaultdict(list)
    for entry in sorted(entries, key=lambda e: e.seq):
        if entry.is_open_wait:
            families[entry.content.family or legacy_family(entry)].append(entry)
    groups, closing = [], []
    for family, members in families.items():
        if len(members) > 1:
            groups.append(CleanupGroup(family, members[-1].ref, tuple(e.ref for e in members[:-1])))
            closing.extend(members[:-1])
    return tuple(sorted(groups, key=lambda g: -len(g.closed))), closing


def run_cleanup(
    paths: BriefPaths, now: datetime, apply: bool, undo_for: Callable[[str], UndoAction]
) -> CleanupReport:
    """Plan the cleanup and, with `apply`, write it as one batch plus one decision.

    Args:
        paths: The state files.
        now: The current time (aware).
        apply: False for a dry run, which writes nothing.
        undo_for: Builds the decision's undo action from the op id.

    Returns:
        The counts and groups. Applied (and something closed) it holds the op and
        the decision's ref.

    Raises:
        BriefLogError: The lock timed out, or the log couldn't be written.
    """
    after = stale_after(paths)
    if apply:
        with state_lock(paths):
            return _run(paths, now, after, undo_for, apply)
    return _run(paths, now, after, undo_for, apply)


def _run(
    paths: BriefPaths,
    now: datetime,
    after: timedelta,
    undo_for: Callable[[str], UndoAction],
    apply: bool,
) -> CleanupReport:
    # When applying this runs inside the lock, so the plan is the one that's written.
    entries = current_entries(paths)
    groups, closing = plan_cleanup(entries)
    counted = [e for e in entries if e.is_open_wait and not is_stale(e, now, after)]
    closing_keys = {e.key for e in closing}
    report = CleanupReport(
        needs_you_before=len(counted),
        needs_you_after=sum(1 for e in counted if e.key not in closing_keys),
        superseded=len(closing),
        stale_after=sum(
            1 for e in entries if is_stale(e, now, after) and e.key not in closing_keys
        ),
        groups=groups,
    )
    if not apply or not closing:
        return report
    op = new_op_id()
    count = len(closing)  # the lock is held, so every one of them is written
    decision = NewEntry(
        kind="decision",
        title=f"Brief cleanup closed {count} superseded waits",
        key=f"brief:cleanup:{op}",
        detail=f"{op}. Undo reopens all {count}; reopen one with brief reopen <ref>.",
        undo=undo_for(op),
        priority="low",
        source="brief",
    )
    validate_new_entry(decision)  # checked before the batch, so a bad decision writes nothing
    state = LineState(True, "superseded", op)
    append_lines_locked(paths, [(e, state) for e in closing], now)
    try:
        logged = append_locked(paths, decision, now)
    except BriefLogError as error:
        # The batch is already written: say how to undo it, since no decision names the op.
        raise BriefLogError(
            f"{error}; the batch {op} was written, undo it with brief revert {op}"
        ) from error
    return CleanupReport(
        report.needs_you_before,
        report.needs_you_after,
        report.superseded,
        report.stale_after,
        groups,
        op,
        logged.ref,
    )
