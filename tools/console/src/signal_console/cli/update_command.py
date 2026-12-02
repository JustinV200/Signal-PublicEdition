"""`console update check|apply|undo`: the public edition's update button from a terminal.

The same UpdateService as the page's Updates card. A terminal update can't
restart a running console, so it ends by saying how (post-steps' restart line).
Outside the public edition every action says so and exits 1.
"""

import argparse

from signal_console.paths import REPO_ROOT, STATE_DIR
from signal_console.updates import (
    BLOCKED,
    ERROR,
    UPDATE_FILE,
    UpdateBusy,
    UpdateService,
    real_post_tools,
)

NOT_PUBLIC_WORDS = "Updates are only for the public edition of Signal."


def add_update_parser(commands: argparse._SubParsersAction) -> None:
    """Register `console update` on the top-level subparsers."""
    update = commands.add_parser("update", help="check for, apply or undo a Signal update")
    update.add_argument("update_command", choices=["check", "apply", "undo"])
    update.set_defaults(run=run_update)


def run_update(args: argparse.Namespace) -> int:
    """Run one update action, printing its progress. Returns 0 when it worked, else 1."""
    service = UpdateService(
        REPO_ROOT, STATE_DIR / UPDATE_FILE, real_post_tools(REPO_ROOT, STATE_DIR, None)
    )
    if not service.is_available():
        print(NOT_PUBLIC_WORDS)
        return 1
    if args.update_command == "check":
        view = service.check()
        print(view["message"])
        for path in view["conflicts"]:
            print(f"  clashes: {path}")
        return 1 if view["state"] in (BLOCKED, ERROR) else 0
    refusal = service.apply_refusal() if args.update_command == "apply" else service.undo_refusal()
    if refusal is not None:
        print(refusal)
        return 1
    job = service.apply if args.update_command == "apply" else service.undo
    try:
        return 0 if job(print) else 1
    except UpdateBusy as busy:  # the page started one since the refusal check
        print(busy)
        return 1
