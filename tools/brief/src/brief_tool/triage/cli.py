"""`brief triage run [--apply] [--rules-only]`: the daily tidy of the brief's open waits.

Rules plan the exact duplicates and recurring copies; unless `--rules-only` (or usage says
pause, or the model fails) one tool-less Haiku turn may add merges and stale marks, which
signal_brief.triage checks before anything is written. A dry run unless `--apply`. Output
holds refs and counts only, never a title. A model fallback is still success (exit 0).
"""

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from signal_brief import (
    BriefPaths,
    Entry,
    TriagePlan,
    TriageReport,
    apply_triage,
    current_entries,
    local_now,
    model_pool,
    parse_proposals,
    rule_plan,
    stale_after,
)

from brief_tool.triage.model import TriageModelError, ask_triage_model
from brief_tool.triage.prompt import model_input
from brief_tool.triage.usage_gate import model_gate
from brief_tool.undo_actions import revert_action
from brief_tool.upkeep_cli import guarded


@dataclass(frozen=True)
class _Snapshot:
    """The log as one run first read it."""

    entries: list[Entry]
    now: datetime
    after: timedelta


def add_triage_parser(commands: Any) -> None:
    """`brief triage run [--apply] [--rules-only]`."""
    triage = commands.add_parser("triage", help="the daily tidy of open waits")
    run = triage.add_subparsers(dest="triage_command", required=True).add_parser(
        "run", help="plan the tidy (a dry run unless --apply)"
    )
    run.add_argument("--apply", action="store_true", help="write it (default: dry run)")
    run.add_argument("--rules-only", action="store_true", help="no usage check, no model")
    run.set_defaults(handler=guarded(_run_triage))


def _run_triage(args: argparse.Namespace) -> str:
    paths, now = BriefPaths(), local_now()
    snapshot = _Snapshot(current_entries(paths), now, stale_after(paths))
    plan = rule_plan(snapshot.entries, now, snapshot.after)
    words = "model: off (--rules-only)"
    if not args.rules_only:
        plan, words = _model_step(snapshot, plan)
    report = apply_triage(paths, plan, now, revert_action, args.apply)
    return format_triage(report, args.apply, words)


def _model_step(snapshot: _Snapshot, plan: TriagePlan) -> tuple[TriagePlan, str]:
    """The plan plus the model's checked proposals, and one line saying what the model did."""
    pool = model_pool(snapshot.entries, snapshot.now, snapshot.after, plan)
    if not pool:
        return plan, "model: nothing to ask"
    refusal = model_gate()
    if refusal:
        return plan, f"model: skipped, {refusal}"
    try:
        text = ask_triage_model(model_input(pool, snapshot.now))
    except TriageModelError as error:
        return plan, f"model: failed ({error}); rules only"
    proposals = parse_proposals(text, pool, snapshot.now)
    proposed = len(proposals.merges) + len(proposals.stale) + proposals.refused
    words = f"model: {proposed} proposed, {proposals.refused} refused"
    if proposals.error:
        words += f" ({proposals.error})"
    return plan.with_model(proposals.merges, proposals.stale), words


def format_triage(report: TriageReport, applied: bool, model_words: str) -> str:
    """The run's answer: counts and refs only, never a title."""
    plan = report.plan
    mode = "applied" if applied else "dry run; --apply to write"
    dupes = sum(1 for c in plan.closes if c.reason == "duplicate")
    merged = sum(len(g.refs) for g in plan.merges)
    lines = [
        f"Brief triage ({mode}): trimmed {report.trimmed}, "
        f"needs you {report.needs_you_before} -> {report.needs_you_after}",
        f"duplicates closed {dupes}, old copies closed {len(plan.closes) - dupes}, "
        f"merged {merged} waits into {len(plan.merges)}, marked stale {len(plan.stale)}; "
        f"protected {report.protected}; dropped on re-check {report.dropped}",
        model_words,
    ]
    if report.summary_ref:
        lines.append(
            f"Logged {report.summary_ref}: brief_undo {report.summary_ref} "
            f"reverts all of it ({report.op})."
        )
    return "\n".join(lines)
