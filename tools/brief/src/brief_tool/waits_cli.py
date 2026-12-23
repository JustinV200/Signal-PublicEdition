"""The `brief waits` command: the open waits and which agent logged each.

    brief waits [--json]

Prints one `ref logger title` line per open wait, or with `--json` a list of
{"ref", "logger", "title"} objects. The sessions daemon reads it to see which
managers still have something waiting on the owner. Exit 0, also when there are none.
Stale and snoozed waits are listed too: they're still open, so any of them
must block a manager's auto-close.
"""

import argparse
import json
import sys
from typing import Any

from signal_brief import BriefLogError, BriefPaths, compose, local_now

EXIT_FAILED = 1


def add_waits_parser(commands: Any) -> None:
    """Add the `waits` command to the CLI's subparsers."""
    waits = commands.add_parser("waits", help="list the open waits and who logged them")
    waits.add_argument("--json", action="store_true", help="print JSON instead of lines")
    waits.set_defaults(handler=_run_waits)


def _run_waits(args: argparse.Namespace) -> int:
    try:
        brief = compose(BriefPaths(), now=local_now())
    except BriefLogError as error:
        print(f"brief: {error}", file=sys.stderr)
        return EXIT_FAILED
    # items leave out stale and snoozed waits; they are open too, so add them (by ref).
    entries = {e.ref: e for e in (*brief.items, *brief.stale, *brief.snoozed)}
    waits = [
        {"ref": entry.ref, "logger": entry.content.logger, "title": entry.content.title}
        for entry in entries.values()
        if entry.content.kind == "waiting"
    ]
    if args.json:
        print(json.dumps(waits))
    else:
        for wait in waits:
            print(f"{wait['ref']} {wait['logger']} {wait['title']}")
    return 0
