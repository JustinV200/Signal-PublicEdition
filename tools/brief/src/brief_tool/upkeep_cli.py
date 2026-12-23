"""The `brief` upkeep commands: stale, tidy, merge, reopen, revert and cleanup.

    brief stale [--plain]
    brief tidy {stale,superseded,duplicate} REF [REF ...]
    brief merge REF REF [REF ...] [--title-from REF]   # fold waits into one
    brief reopen REF
    brief revert OP
    brief cleanup [--apply]        # a dry run unless --apply

Each handler prints one answer, or `brief: <error>` on stderr with exit 1.
`cleanup --apply` closes older copies of recurring waits in one batch and logs one
decision whose undo (`brief revert OP`) reopens the batch.
"""

import argparse
import sys
from collections.abc import Callable
from typing import Any

from signal_brief import (
    BriefLogError,
    BriefPaths,
    CleanupReport,
    local_now,
    merge_entries,
    reopen_entry,
    revert_op,
    run_cleanup,
)

from brief_tool.undo_actions import revert_action
from brief_tool.upkeep_views import TIDY_ACTIONS, stale_framed, stale_text, tidy

EXIT_FAILED = 1
MAX_GROUPS_SHOWN = 20


def add_upkeep_parsers(commands: Any) -> None:
    """Add the upkeep commands to the CLI's subparsers."""
    stale = commands.add_parser("stale", help="list the stale waits (not counted as needing you)")
    stale.add_argument(
        "--plain", action="store_true", help="markdown even when piped (not for models)"
    )
    stale.set_defaults(handler=guarded(_run_stale))
    tidy_parser = commands.add_parser("tidy", help="mark waits stale, superseded or duplicate")
    tidy_parser.add_argument("action", choices=TIDY_ACTIONS)
    tidy_parser.add_argument("refs", nargs="+", metavar="REF")
    tidy_parser.set_defaults(handler=guarded(_run_tidy))
    merge = commands.add_parser("merge", help="fold open waits into one (brief revert splits them)")
    merge.add_argument("refs", nargs="+", metavar="REF")
    merge.add_argument("--title-from", help="the ref whose title the merged wait takes")
    merge.set_defaults(handler=guarded(_run_merge))
    reopen = commands.add_parser("reopen", help="reopen a closed or stale item")
    reopen.add_argument("ref")
    reopen.set_defaults(handler=guarded(_run_reopen))
    revert = commands.add_parser(
        "revert", help="undo a batch (tidy, merge, cleanup or triage run) by its op id"
    )
    revert.add_argument("op")
    revert.set_defaults(handler=guarded(_run_revert))
    cleanup = commands.add_parser("cleanup", help="close old copies of recurring waits")
    cleanup.add_argument("--apply", action="store_true", help="write it (default: dry run)")
    cleanup.set_defaults(handler=guarded(_run_cleanup))


def guarded(run: Callable[[argparse.Namespace], str]) -> Callable[[argparse.Namespace], int]:
    """Print run's answer, or its BriefLogError/ValueError as `brief: <error>` and exit 1."""

    def handler(args: argparse.Namespace) -> int:
        try:
            print(run(args))
        except (BriefLogError, ValueError) as error:
            print(f"brief: {error}", file=sys.stderr)
            return EXIT_FAILED
        return 0

    return handler


def _run_stale(args: argparse.Namespace) -> str:
    # Piped means a model ran it: frame the titles, which can hold outside text.
    show = stale_text if args.plain or sys.stdout.isatty() else stale_framed
    return show(BriefPaths(), local_now())


def _run_tidy(args: argparse.Namespace) -> str:
    return tidy(BriefPaths(), args.action, args.refs, local_now())


def _run_merge(args: argparse.Namespace) -> str:
    result = merge_entries(BriefPaths(), args.refs, args.title_from, local_now())
    merged, *closed = result.changed
    return (
        f"Merged {', '.join(e.ref for e in closed)} into {merged.ref} ({result.op}). "
        f"brief revert {result.op} splits them again."
    )


def _run_reopen(args: argparse.Namespace) -> str:
    return f"Reopened {reopen_entry(BriefPaths(), args.ref, local_now()).ref}."


def _run_revert(args: argparse.Namespace) -> str:
    result = revert_op(BriefPaths(), args.op, local_now())
    # A reverted merge also closes its merged wait, which isn't a reopen.
    reopened = sum(1 for e in result.changed if not e.resolved)
    merged = len(result.changed) - reopened
    return f"Reopened {reopened} ({result.op})." + (f" Closed {merged} merged." if merged else "")


def _run_cleanup(args: argparse.Namespace) -> str:
    report = run_cleanup(BriefPaths(), local_now(), args.apply, revert_action)
    return format_cleanup(report, args.apply)


def format_cleanup(report: CleanupReport, applied: bool) -> str:
    """The cleanup's answer: counts, then the largest families (refs and family keys only)."""
    mode = "applied" if applied else "dry run; --apply to write"
    lines = [
        f"Brief cleanup ({mode})",
        f"needs you: {report.needs_you_before} -> {report.needs_you_after}",
        f"superseded: {report.superseded} in {len(report.groups)} families",
        f"stale, not counted: {report.stale_after} (derived from age, nothing written)",
    ]
    for group in report.groups[:MAX_GROUPS_SHOWN]:
        lines.append(f"family {group.family}: keep {group.kept}, close {len(group.closed)}")
    if len(report.groups) > MAX_GROUPS_SHOWN:
        lines.append(f"...and {len(report.groups) - MAX_GROUPS_SHOWN} more families")
    if report.decision_ref:
        lines.append(
            f"Logged {report.decision_ref}: brief_undo {report.decision_ref} "
            f"reopens all {report.superseded} ({report.op})."
        )
    return "\n".join(lines)
