"""What triage would do: the plan by rules, and the waits the model may look at.

Only open, non-stale, unprotected waits are eligible. Rules find exact duplicates and
recurring copies (cleanup's family rule); the model's merges and stale marks are added to
the plan later, after proposals.py has checked them. Pure: nothing here writes.
"""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from signal_brief.log import Entry
from signal_brief.triage.protect import protected_reasons
from signal_brief.upkeep import MergeGroup, is_snoozed, is_stale, plan_cleanup

MAX_MODEL_WAITS = 60  # newest-touched first


@dataclass(frozen=True)
class Close:
    """One rule close: `ref` closes with `reason` ("duplicate" or "superseded"); `kept` stays."""

    ref: str
    kept: str
    reason: str


@dataclass(frozen=True)
class TriagePlan:
    """What triage will do, as refs: closes, merges and stale marks."""

    closes: tuple[Close, ...] = ()
    merges: tuple[MergeGroup, ...] = ()
    stale: tuple[str, ...] = ()

    def touched(self) -> set[str]:
        """Every ref this plan closes, keeps, merges or marks (upper-case refs)."""
        refs = {c.ref for c in self.closes} | {c.kept for c in self.closes}
        refs |= {ref for group in self.merges for ref in group.refs}
        refs |= set(self.stale)
        return {ref.upper() for ref in refs}

    def with_model(self, merges: tuple[MergeGroup, ...], stale: tuple[str, ...]) -> "TriagePlan":
        """This plan plus the model's checked proposals."""
        return replace(self, merges=self.merges + merges, stale=self.stale + stale)


def eligible_waits(
    entries: list[Entry], now: datetime, after: timedelta
) -> tuple[list[Entry], int]:
    """Open, non-stale waits triage may act on, and how many open waits are protected.

    Stale waits (derived or marked) are left out: they're already uncounted, and merging
    them would make a fresh, counted wait. So are snoozed ones: the owner put them off on
    purpose, and a stale mark or merge would undo the snooze.
    """
    live = [
        e
        for e in entries
        if e.is_open_wait and not is_snoozed(e, now) and not is_stale(e, now, after)
    ]
    eligible = [e for e in live if not protected_reasons(e, now)]
    return eligible, len(live) - len(eligible)


def rule_plan(entries: list[Entry], now: datetime, after: timedelta) -> TriagePlan:
    """Exact duplicates, then recurring copies, among the eligible waits (pure)."""
    eligible, _ = eligible_waits(entries, now, after)
    closes = _duplicate_closes(eligible)
    already = {c.ref for c in closes}
    groups, _ = plan_cleanup([e for e in eligible if e.ref not in already])
    closes += [Close(ref, group.kept, "superseded") for group in groups for ref in group.closed]
    seq = {e.ref: e.seq for e in eligible}
    return TriagePlan(closes=tuple(sorted(closes, key=lambda c: seq[c.ref])))


def model_pool(
    entries: list[Entry], now: datetime, after: timedelta, plan: TriagePlan
) -> list[Entry]:
    """The waits the model may see: eligible, not touched by `plan`, newest `at` first,
    at most MAX_MODEL_WAITS."""
    eligible, _ = eligible_waits(entries, now, after)
    touched = plan.touched()
    pool = [e for e in eligible if e.ref.upper() not in touched]
    return sorted(pool, key=lambda e: e.at, reverse=True)[:MAX_MODEL_WAITS]


def _duplicate_closes(eligible: list[Entry]) -> list[Close]:
    """Waits with the same title and detail (case and spacing aside): keep the newest."""
    groups: dict[tuple[str, str], list[Entry]] = {}
    for entry in sorted(eligible, key=lambda e: e.seq):
        groups.setdefault((_norm(entry.content.title), _norm(entry.content.detail)), []).append(
            entry
        )
    return [
        Close(entry.ref, members[-1].ref, "duplicate")
        for members in groups.values()
        for entry in members[:-1]
    ]


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())
