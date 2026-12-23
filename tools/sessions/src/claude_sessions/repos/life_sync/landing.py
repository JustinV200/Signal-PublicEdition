"""sync_then_land: commits the main checkout's pending life/ notes, then lands a manager's branch.

Landing fast-forwards the default branch in the main checkout, which git
refuses when the branch changes a file that is dirty there. life/ is edited
live in that checkout, so committing it first (under the shared lock) lets the
branch rebase onto current notes instead.
"""

from collections.abc import Iterable
from pathlib import Path

from claude_sessions.repos import RepoNotFoundError, require_inside_roots
from claude_sessions.repos.life_sync.lock import main_checkout_lock
from claude_sessions.repos.life_sync.sync import FAILED, SKIPPED, LifeSyncResult, sync_life
from claude_sessions.repos.worktrees import LandResult, WorktreeError, land_worktree, run_git

LAND_LOCK_WAIT_S = 120.0


def main_checkout_of(worktree: Path) -> Path:
    """The main checkout a worktree belongs to (the parent of its shared .git folder).

    Raises:
        WorktreeError: git fails.
    """
    common = run_git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common).parent


def sync_then_land(worktree_text: str, roots: Iterable[Path]) -> tuple[LandResult, LifeSyncResult]:
    """Under the main checkout's lock: commit its pending life/ changes, then land.

    A FAILED or SKIPPED sync doesn't stop the land (the land reports its own problems).

    Args:
        worktree_text: The worktree path from the agent's record.
        roots: The configured repo roots.

    Raises:
        WorktreeError: As land_worktree.
        LockBusy: The lock wasn't free within LAND_LOCK_WAIT_S.
    """
    roots = tuple(roots)
    try:
        # Inside the roots before anything is committed: the sync must never touch a repo
        # the land would refuse.
        repo = require_inside_roots(main_checkout_of(Path(worktree_text)), roots)
    except (WorktreeError, RepoNotFoundError):
        # Not one of ours: land_worktree refuses it with the proper message.
        return land_worktree(worktree_text, roots), LifeSyncResult(SKIPPED, "no main checkout")
    with main_checkout_lock(repo, LAND_LOCK_WAIT_S):
        try:
            synced = sync_life(repo)
        except WorktreeError as error:
            synced = LifeSyncResult(FAILED, str(error))
        return land_worktree(worktree_text, roots), synced
