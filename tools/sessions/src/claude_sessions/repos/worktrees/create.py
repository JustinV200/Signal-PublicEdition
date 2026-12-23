"""create_worktree: a new worktree and `mgr/` branch for a manager that writes code (spec 7.2, D4).

The worktree starts from the repo's default branch. Claude Code's gitignored
local files don't follow a worktree, so the main checkout's copies are
copied in (sdk-capabilities item 8): without them the manager would lose the
repo's local permissions, hooks and MCP opt-ins. A file is copied only when
git ignores it in the worktree; otherwise the copy would leave the worktree
dirty for good, so it couldn't be landed or removed.
"""

import logging
import shutil
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from claude_sessions.repos.containment import (
    RepoNotFoundError,
    is_within,
    require_inside_roots,
)
from claude_sessions.repos.worktrees.git import WorktreeError, git_succeeds, run_git
from claude_sessions.repos.worktrees.layout import (
    BRANCH_PREFIX,
    SCRATCH_PREFIX,
    default_branch,
    new_slug,
    worktrees_folder,
)

logger = logging.getLogger(__name__)

# Relative to the checkout; each is copied when the main checkout has it.
LOCAL_FILES = (Path("CLAUDE.local.md"), Path(".claude") / "settings.local.json")


@dataclass(frozen=True)
class NewWorktree:
    """A worktree create_worktree made.

    Attributes:
        path: The worktree folder.
        branch: Its new branch, `mgr/<slug>` (`scratch/<slug>` for a scratch manager).
    """

    path: Path
    branch: str


def create_worktree(
    repo_text: str,
    name: str | None,
    roots: Iterable[Path],
    *,
    scratch: bool = False,
    slug: str | None = None,
) -> NewWorktree:
    """Add a worktree for a new manager and copy the local Claude files into it.

    Args:
        repo_text: The repo's main checkout folder, as the caller gave it.
        name: The manager's label (used in the folder and branch name), or None.
        roots: The configured repo roots; the repo and the worktree must be inside them.
        scratch: Make a throwaway `scratch/` branch instead of `mgr/`.
        slug: The folder and branch name, for a caller that makes its own; else from name.

    Returns:
        The new worktree's folder and branch.

    Raises:
        WorktreeError: The repo is outside the roots, isn't a git repo's top
            folder, or git can't add the worktree.
    """
    roots = tuple(roots)
    try:
        # Checked before git runs at all: git reads a repo's config, which can run programs.
        repo = require_inside_roots(repo_text, roots)
    except RepoNotFoundError as error:
        raise WorktreeError(str(error)) from error
    _require_top_folder(repo)
    folder = worktrees_folder(repo)
    if not any(is_within(folder.resolve(), Path(root).resolve()) for root in roots):
        raise WorktreeError(
            f"{folder} would be outside the repo roots; move the repo down a level."
        )
    slug = slug or new_slug(name)
    path, branch = folder / slug, (SCRATCH_PREFIX if scratch else BRANCH_PREFIX) + slug
    run_git(repo, "worktree", "add", "-b", branch, str(path), default_branch(repo))
    copy_local_files(repo, path)
    return NewWorktree(path, branch)


def copy_local_files(checkout: Path, worktree: Path) -> list[Path]:
    """Copy each of LOCAL_FILES that the checkout has and the worktree ignores; skip the rest.

    Args:
        checkout: The main checkout.
        worktree: The new worktree.

    Returns:
        The relative paths that were copied.

    Raises:
        WorktreeError: git can't be started or times out.
    """
    copied = []
    for relative in LOCAL_FILES:
        source = checkout / relative
        if not source.is_file():
            continue
        # A copy git doesn't ignore would leave the worktree dirty for good.
        if not git_succeeds(worktree, "check-ignore", "-q", relative.as_posix()):
            logger.warning("Not copying %s into %s: git doesn't ignore it", relative, worktree)
            continue
        target = worktree / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied.append(relative)
    return copied


def _require_top_folder(repo: Path) -> None:
    """Refuse a folder that isn't the top of a git checkout (the layout is built from it)."""
    top = Path(run_git(repo, "rev-parse", "--show-toplevel")).resolve()
    if top != repo:
        raise WorktreeError(f"{repo} isn't the top folder of a git repo ({top} is).")
