"""Re-check a triage plan against the log as it is now, then write it as one op.

The plan was made from an earlier read, so under the lock every item is checked again: a wait
that was resolved, re-logged (touched after the run began) or became protected since drops its
item, and a merge group with one bad ref drops whole. What passes is written as one op plus one
"Brief triage trimmed N" decision whose undo reverts the op. A dry run does the same checks and
writes nothing.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta

from signal_brief.log import (
    STALE_REASON,
    Entry,
    LineState,
    UndoAction,
    append_lines_locked,
    append_locked,
    current_entries,
    new_op_id,
    validate_new_entry,
)
from signal_brief.paths import BriefPaths
from signal_brief.store import BriefLogError, state_lock
from signal_brief.triage.plan import TriagePlan, eligible_waits
from signal_brief.triage.summary import TriageReport, summary_entry
from signal_brief.upkeep import (
    MERGE_KEY_PREFIX,
    is_snoozed,
    is_stale,
    stale_after,
    write_merge_locked,
)


def apply_triage(
    paths: BriefPaths,
    plan: TriagePlan,
    now: datetime,
    undo_for: Callable[[str], UndoAction],
    apply: bool,
) -> TriageReport:
    """Re-check `plan` against the log as it is now and, with `apply`, write it as one op plus
    one "Brief triage trimmed N" decision. A dry run writes nothing.

    Args:
        paths: The state files.
        plan: What triage means to do.
        now: The current time (aware).
        undo_for: Builds the decision's undo action from the op id.
        apply: False for a dry run.

    Returns:
        The counts after the re-check; applied (and something changed) it holds the op, the
        merged waits' refs and the decision's ref.

    Raises:
        BriefLogError: The lock or a write failed (once anything is written, the message names
            the op and `brief revert <op>`, like cleanup's).
    """
    after = stale_after(paths)
    if apply:
        with state_lock(paths):
            return _run(paths, plan, now, after, undo_for, apply)
    return _run(paths, plan, now, after, undo_for, apply)


def _run(
    paths: BriefPaths,
    plan: TriagePlan,
    now: datetime,
    after: timedelta,
    undo_for: Callable[[str], UndoAction],
    apply: bool,
) -> TriageReport:
    entries = current_entries(paths)
    eligible, protected = eligible_waits(entries, now, after)
    by_ref = {e.ref.upper(): e for e in eligible}
    kept, dropped = _recheck(plan, by_ref, now)
    counted = {
        e.ref.upper()
        for e in entries
        if e.is_open_wait and not is_snoozed(e, now) and not is_stale(e, now, after)
    }
    report = TriageReport(kept, dropped, protected, len(counted), _projected(counted, kept))
    if not apply or not (kept.closes or kept.merges or kept.stale):
        return report
    return _write(paths, report, by_ref, now, undo_for)


def _recheck(plan: TriagePlan, by_ref: dict[str, Entry], now: datetime) -> tuple[TriagePlan, int]:
    """The plan's items whose waits are all still eligible and untouched since `now`, and how
    many were dropped. A wait re-logged with new text has a later `at`, so it drops its item."""
    # The log stores whole seconds and `now` has microseconds, so compare against the start of
    # now's second: a same-second re-log can't be told apart, and failing closed drops it.
    cutoff = now.replace(microsecond=0)
    used: set[str] = set()  # a ref used twice keeps its first use

    def present(ref: str) -> bool:
        entry = by_ref.get(ref.upper())
        return entry is not None and entry.at < cutoff

    def usable(refs: list[str]) -> bool:
        wanted = [r.upper() for r in refs]
        if not all(present(r) for r in wanted) or used.intersection(wanted):
            return False
        if len(set(wanted)) != len(wanted):
            return False
        used.update(wanted)
        return True

    closes = [c for c in plan.closes if present(c.kept) and usable([c.ref])]
    merges = [
        g
        for g in plan.merges
        if g.title_from.upper() in {r.upper() for r in g.refs} and usable(list(g.refs))
    ]
    stale = [r for r in plan.stale if usable([r])]
    dropped = len(plan.closes) + len(plan.merges) + len(plan.stale)
    dropped -= len(closes) + len(merges) + len(stale)
    return TriagePlan(tuple(closes), tuple(merges), tuple(stale)), dropped


def _projected(counted: set[str], plan: TriagePlan) -> int:
    """Open, non-stale waits left once `plan` is written (each merge adds its new wait)."""
    gone = {c.ref.upper() for c in plan.closes}
    gone |= {r.upper() for g in plan.merges for r in g.refs}
    gone |= {r.upper() for r in plan.stale}
    return len(counted) - len(gone & counted) + len(plan.merges)


def _write(
    paths: BriefPaths,
    report: TriageReport,
    by_ref: dict[str, Entry],
    now: datetime,
    undo_for: Callable[[str], UndoAction],
) -> TriageReport:
    """Write the merges, then every close and mark in one append, then the decision."""
    plan, op = report.plan, new_op_id()
    merged_refs: list[str] = []
    started = False  # once true, a failure leaves a half-written batch to name
    try:
        for number, group in enumerate(plan.merges, start=1):
            members = sorted((by_ref[r.upper()] for r in group.refs), key=lambda e: e.seq)
            key = f"{MERGE_KEY_PREFIX}{op}:{number}"
            title_entry = by_ref[group.title_from.upper()]
            merged_refs.append(write_merge_locked(paths, members, title_entry, key, op, now).ref)
            started = True
        append_lines_locked(paths, _line_changes(plan, by_ref, op), now)
        started = True
        done = replace(report, op=op, merged_refs=tuple(merged_refs))
        if done.trimmed <= 0:
            return done
        decision = summary_entry(done, undo_for(op))
        validate_new_entry(decision)
        return replace(done, summary_ref=append_locked(paths, decision, now).ref)
    except (BriefLogError, ValueError) as error:
        if not started:
            raise
        raise BriefLogError(
            f"{error}; the batch {op} was written in part, undo it with brief revert {op}"
        ) from error


def _line_changes(
    plan: TriagePlan, by_ref: dict[str, Entry], op: str
) -> list[tuple[Entry, LineState]]:
    """Each close, each merge source (closed as duplicate) and each stale mark, under `op`."""
    changes = [(by_ref[c.ref.upper()], LineState(True, c.reason, op)) for c in plan.closes]
    for group in plan.merges:
        changes += [(by_ref[r.upper()], LineState(True, "duplicate", op)) for r in group.refs]
    changes += [(by_ref[r.upper()], LineState(False, STALE_REASON, op)) for r in plan.stale]
    return changes
