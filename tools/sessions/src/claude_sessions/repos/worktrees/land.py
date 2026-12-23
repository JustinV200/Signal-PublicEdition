"""land_worktree: puts a manager's reviewed branch onto the default branch, never forcing (7.2, D9).

Steps: fetch origin (when the repo has one), fast-forward the main
checkout's default branch to origin's, rebase the manager's branch onto it
in the worktree, then fast-forward the default branch to the rebased branch.
Nothing is pushed. A rebase conflict is aborted, leaving the worktree as it
was, and reported as needs_you with the conflicting files, so the manager can
resolve it in its worktree and land again.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from claude_sessions.repos.worktrees.git import git_result, git_succeeds, run_git
from claude_sessions.repos.worktrees.layout import (
    OwnedWorktree,
    default_branch,
    find_owned_worktree,
    is_private_folder,
)

REMOTE = "origin"
LANDED = "landed"
NEEDS_YOU = "needs_you"


@dataclass(frozen=True)
class LandResult:
    """How a land went.

    Attributes:
        status: LANDED or NEEDS_YOU.
        reason: What happened, in a line.
        files: The conflicting files when a rebase conflicted, else empty.
    """

    status: str
    reason: str
    files: list[str] = field(default_factory=list)


def land_worktree(worktree_text: str, roots: Iterable[Path]) -> LandResult:
    """Rebase a manager worktree's branch onto the default branch and fast-forward it there.

    Args:
        worktree_text: The worktree path from the agent's record.
        roots: The configured repo roots.

    Returns:
        LANDED, or NEEDS_YOU with the reason (and conflicting files) when it
        can't be done without someone deciding.

    Raises:
        WorktreeError: The path isn't a manager worktree, or git fails for a
            reason other than a conflict or a non-fast-forward.
    """
    owned = find_owned_worktree(worktree_text, roots)
    target = default_branch(owned.repo)
    if owned.is_scratch:
        return LandResult(
            NEEDS_YOU, f"{owned.branch} is a scratch worktree; scratch work is never landed."
        )
    if is_private_folder(owned.path):
        # A land runs in an agent's shell, and would show it what a private job wrote.
        return LandResult(NEEDS_YOU, f"{owned.branch} is a private job's; the owner lands it.")
    blocker = _blocker(owned, target)
    if blocker is not None:
        return LandResult(NEEDS_YOU, blocker)
    conflict = _rebase(owned.path, target)
    if conflict is not None:
        return conflict
    merged = git_result(owned.repo, "merge", "--ff-only", owned.branch)
    if merged.returncode != 0:
        return LandResult(NEEDS_YOU, f"{target} couldn't fast-forward: {merged.stderr.strip()}")
    return LandResult(LANDED, f"{owned.branch} landed on {target} at {_head(owned.repo)}.")


def _blocker(owned: OwnedWorktree, target: str) -> str | None:
    """Sync the default branch with origin; return why landing can't go on, or None."""
    if run_git(owned.repo, "symbolic-ref", "--short", "HEAD") != target:
        return f"The main checkout {owned.repo} isn't on {target}."
    if run_git(owned.path, "status", "--porcelain"):
        return f"{owned.path} has uncommitted changes; commit them first."
    if REMOTE not in run_git(owned.repo, "remote").split():
        return None
    run_git(owned.repo, "fetch", REMOTE)
    upstream = f"refs/remotes/{REMOTE}/{target}"
    if not git_succeeds(owned.repo, "rev-parse", "--verify", "--quiet", upstream):
        return None
    synced = git_result(owned.repo, "merge", "--ff-only", upstream)
    if synced.returncode != 0:
        return f"Local {target} and {REMOTE}/{target} have diverged: {synced.stderr.strip()}"
    return None


def _rebase(worktree: Path, target: str) -> LandResult | None:
    """Rebase onto target; on failure abort it and return NEEDS_YOU with the conflicting files.

    A failure that isn't a conflict reports git's own message instead.
    """
    rebased = git_result(worktree, "rebase", target)
    if rebased.returncode == 0:
        return None
    files = run_git(worktree, "diff", "--name-only", "--diff-filter=U").splitlines()
    if not files:
        # Not run_git: a rebase that failed before starting has nothing to abort,
        # and that abort error would hide git's real reason.
        git_result(worktree, "rebase", "--abort")
        detail = rebased.stderr.strip() or rebased.stdout.strip()
        return LandResult(NEEDS_YOU, f"Rebasing onto {target} failed: {detail}")
    run_git(worktree, "rebase", "--abort")
    reason = f"Rebasing onto {target} conflicted; resolve it in the worktree and land again."
    return LandResult(NEEDS_YOU, reason, files)


def _head(repo: Path) -> str:
    """The short commit id the main checkout is at."""
    return run_git(repo, "rev-parse", "--short", "HEAD")
