"""is_shared: may this path on this branch leave the machine? One answer for every code unit."""

import fnmatch

from signal_rooms.code.repos.links import LinkedRepo
from signal_rooms.code.repos.patterns import BUILTIN_EXCLUDES, is_excluded, path_segments


def effective_excludes(repo: LinkedRepo) -> tuple[str, ...]:
    """The built-in excludes plus the member's own (the built-ins can't be removed)."""
    return BUILTIN_EXCLUDES + repo.rules.exclude


def _branch_allowed(branches: tuple[str, ...] | None, branch: str) -> bool:
    if branches is None:
        return True  # every branch, including a detached HEAD ("")
    return bool(branch) and any(fnmatch.fnmatchcase(branch, pattern) for pattern in branches)


def is_branch_shared(repo: LinkedRepo, branch: str) -> bool:
    """True when sharing is on and the branch rule allows `branch` ("" is a detached HEAD)."""
    return repo.rules.shared and _branch_allowed(repo.rules.branches, branch)


def _in_folders(folders: tuple[str, ...] | None, segments: tuple[str, ...]) -> bool:
    if folders is None:
        return True
    for folder in folders:
        parts = path_segments(folder)
        if parts is not None and segments[: len(parts)] == parts:
            return True
    return False


def is_shared(repo: LinkedRepo, branch: str, path: str) -> bool:
    """True only when sharing is on, the branch and folder rules allow it and nothing excludes it.

    Args:
        repo: The linked repo with its rules.
        branch: The checked-out branch ("" for a detached HEAD).
        path: The repo-relative path with '/' separators.

    Returns:
        False for any path that can't be put in one plain form (fail closed).

    Callers that read the working tree must also refuse symlinks, reparse points and hardlinks,
    and check the real path stays under the repo's toplevel: this only judges the name.
    """
    if not isinstance(branch, str) or not isinstance(path, str):
        return False
    rules = repo.rules
    if not is_branch_shared(repo, branch):
        return False
    segments = path_segments(path)
    if segments is None or not _in_folders(rules.folders, segments):
        return False
    return not is_excluded(segments, effective_excludes(repo))
