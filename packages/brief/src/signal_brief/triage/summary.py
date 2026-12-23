"""The run's report, and the one "Brief triage trimmed N" decision logged from it.

The decision's text holds refs and counts only, never a title, so nothing outside the
log's own words lands in a trusted entry. Its undo reverts the whole run's op.
"""

from dataclasses import dataclass

from signal_brief.log import MAX_DETAIL_CHARS, NewEntry, UndoAction
from signal_brief.triage.plan import TriagePlan

# How many refs a list shows before "and N more", tried in turn until the detail fits.
_LIST_LIMITS = (20, 10, 5, 2)


@dataclass(frozen=True)
class TriageReport:
    """What a triage would do or did (refs and counts only).

    Attributes:
        plan: The plan as it stands after the re-check.
        dropped: Plan items the re-check dropped (changed since, or protected now).
        protected: Open, non-stale waits left alone as protected.
        needs_you_before: Open, non-stale waits now.
        needs_you_after: The same once the plan is applied (projected).
        op: The op id when applied and something changed, else "".
        merged_refs: Refs of the merged waits created (applied only).
        summary_ref: The "trimmed N" decision's ref when applied and N > 0, else "".
    """

    plan: TriagePlan
    dropped: int
    protected: int
    needs_you_before: int
    needs_you_after: int
    op: str = ""
    merged_refs: tuple[str, ...] = ()
    summary_ref: str = ""

    @property
    def trimmed(self) -> int:
        """How many fewer waits need the owner."""
        return self.needs_you_before - self.needs_you_after


def summary_entry(report: TriageReport, undo: UndoAction) -> NewEntry:
    """The run's "Brief triage trimmed N" decision, from a report that already has its op and
    merged_refs (summary_ref still ""). Refs and counts only."""
    detail = ""
    for limit in _LIST_LIMITS:
        detail = _detail(report, limit)
        if len(detail) <= MAX_DETAIL_CHARS:
            break
    return NewEntry(
        kind="decision",
        title=f"Brief triage trimmed {report.trimmed}",
        key=f"brief:triage:{report.op}",
        detail=detail[:MAX_DETAIL_CHARS],
        undo=undo,
        priority="low",
        source="brief",
    )


def _detail(report: TriageReport, limit: int) -> str:
    plan = report.plan
    dupes = [c.ref for c in plan.closes if c.reason == "duplicate"]
    copies = [c.ref for c in plan.closes if c.reason == "superseded"]
    merges = [
        f"{'+'.join(g.refs)} into {into}"
        for g, into in zip(plan.merges, report.merged_refs, strict=False)
    ]
    parts = [f"{report.op}."]
    for label, items in (
        ("Duplicates closed", dupes),
        ("Old copies closed", copies),
        ("Merged", merges),
        ("Marked stale", list(plan.stale)),
    ):
        if items:
            parts.append(f"{label}: {_listed(items, limit)}.")
    parts.append(f"Left alone as protected: {report.protected}.")
    parts.append("Undo reopens all of it; reopen one with brief reopen <ref>.")
    return " ".join(parts)


def _listed(items: list[str], limit: int) -> str:
    text = ", ".join(items[:limit])
    return f"{text}, and {len(items) - limit} more" if len(items) > limit else text
