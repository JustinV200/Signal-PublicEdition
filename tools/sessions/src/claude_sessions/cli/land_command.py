"""`sessions land AGENT_ID`: land a manager's reviewed branch onto the default branch (spec 7.2).

Runs in the calling process (the manager's own Bash), not as a daemon op. It
reads the agent's worktree from agents.json and hands it to
repos.life_sync.sync_then_land: under the main checkout's lock it commits the
pending life/ notes, then calls land_worktree, which re-checks that the path
is a manager worktree before touching it. Prints the result (plus a short
`life_sync` summary) as one JSON line; exit 1 when it needs someone (a
conflict, the main checkout isn't ready, or another land holds the lock).
"""

import argparse
import dataclasses
import json

from claude_sessions.cli.command import add_command
from claude_sessions.config import Settings, agents_file
from claude_sessions.repos.life_sync import LockBusy, sync_then_land
from claude_sessions.repos.worktrees import LANDED, NEEDS_YOU, WorktreeError

EXIT_LANDED = 0
EXIT_NEEDS_YOU = 1
BUSY_REASON = "Another land or life sync is running; try again in a minute."


def run_land(args: argparse.Namespace, settings: Settings) -> int:
    """`sessions land AGENT_ID`: rebase the agent's branch and fast-forward the default branch.

    Raises:
        WorktreeError: No such agent, it has no worktree, or git failed.
    """
    # Imported here: the daemon package loads the SDK, which only this command needs.
    from claude_sessions.daemon.session import SessionStore

    # Read-only: only the daemon, which saves what it loaded, copies or moves the file.
    records = SessionStore(agents_file(settings.state_dir)).load(is_read_only=True)
    record = next((record for record in records if record.id == args.agent_id), None)
    if record is None or not record.worktree:
        raise WorktreeError(f"Agent {args.agent_id!r} has no worktree in agents.json.")
    # The record's flag counts too: an agent could rename its branch away from scratch/.
    if record.scratch:
        raise WorktreeError(
            f"Agent {args.agent_id!r} is a scratch manager; scratch work is never landed."
        )
    try:
        result, synced = sync_then_land(record.worktree, settings.repo_roots)
    except LockBusy:
        busy = {"status": NEEDS_YOU, "reason": BUSY_REASON, "files": []}
        print(json.dumps(busy))
        return EXIT_NEEDS_YOU
    summary = {
        "status": synced.status,
        "commit": synced.commit,
        "skipped_count": len(synced.skipped),
    }
    print(json.dumps({**dataclasses.asdict(result), "life_sync": summary}))
    return EXIT_LANDED if result.status == LANDED else EXIT_NEEDS_YOU


def add_land_command(subparsers: argparse._SubParsersAction) -> None:
    """Register `land` on the CLI's subparsers.

    Args:
        subparsers: From ArgumentParser.add_subparsers().
    """
    land = add_command(
        subparsers, "land", "rebase a manager's branch and fast-forward the default", run_land
    )
    land.add_argument("agent_id", help="the manager's agent id, e.g. s-1a2b3c4d")
