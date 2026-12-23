"""`sessions life-sync`: commit the main checkout's pending life/ notes as one commit.

Prints the result as one JSON line (what was committed, what was skipped and
why); exit 0 when it committed or had nothing to commit. `--dry-run` only
reports: it takes no lock and writes nothing. It never pushes.
"""

import argparse
import dataclasses
import json

from claude_sessions.cli.command import add_command
from claude_sessions.config import REPO_ROOT, Settings
from claude_sessions.repos import require_inside_roots
from claude_sessions.repos.life_sync import (
    NOTHING,
    SKIPPED,
    SYNCED,
    LockBusy,
    main_checkout_lock,
    sync_life,
)
from claude_sessions.repos.worktrees import WorktreeError

EXIT_OK = 0
EXIT_NOT_DONE = 1
MESSAGE_PREFIX = "life:"
LOCK_WAIT_S = 60.0


def _fail(reason: str) -> int:
    """Print a skipped result with the reason and return the not-done exit code."""
    print(json.dumps({"status": SKIPPED, "reason": reason}))
    return EXIT_NOT_DONE


def run_life_sync(args: argparse.Namespace, settings: Settings) -> int:
    """`sessions life-sync [--repo PATH] [--message TEXT] [--dry-run]`.

    Raises:
        RepoNotFoundError: --repo is outside the repo roots.
        WorktreeError: git fails.
    """
    if args.message is not None and not args.message.startswith(MESSAGE_PREFIX):
        return _fail(f"--message must start with {MESSAGE_PREFIX!r}")
    repo = require_inside_roots(args.repo or REPO_ROOT, settings.repo_roots)
    if not (repo / ".git").is_dir():
        raise WorktreeError(f"{repo} is not a main checkout (no .git folder).")
    try:
        if args.dry_run:
            result = sync_life(repo, dry_run=True)
        else:
            with main_checkout_lock(repo, wait_s=LOCK_WAIT_S):
                result = sync_life(repo, message=args.message)
    except LockBusy:
        return _fail("Another land or life sync is running; try again in a minute.")
    print(json.dumps(dataclasses.asdict(result)))
    return EXIT_OK if result.status in (SYNCED, NOTHING) else EXIT_NOT_DONE


def add_life_sync_command(subparsers: argparse._SubParsersAction) -> None:
    """Register `life-sync` on the CLI's subparsers."""
    command = add_command(
        subparsers, "life-sync", "commit the main checkout's pending life/ notes", run_life_sync
    )
    command.add_argument("--repo", help="the main checkout (default: this Signal repo)")
    command.add_argument("--message", help='commit subject; must start with "life:"')
    command.add_argument("--dry-run", action="store_true", help="only list what would happen")
