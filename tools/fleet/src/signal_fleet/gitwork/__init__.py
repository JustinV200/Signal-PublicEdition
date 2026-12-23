"""Git for the move: snapshot a repository on the old PC, carry it in a bundle.

Public API of signal_fleet.gitwork.
"""

from signal_fleet.gitwork.bundle import fetch_bundle, verify_bundle, write_bundle
from signal_fleet.gitwork.git import (
    GitError,
    commit_of,
    git_names,
    git_path,
    git_text,
    is_ancestor,
    run_git,
)
from signal_fleet.gitwork.snapshot import (
    carried_files,
    drop_temp_refs,
    ignored_files,
    nested_repos,
    snapshot_repo,
    submodules,
    worktrees,
)

__all__ = [
    "GitError",
    "carried_files",
    "commit_of",
    "drop_temp_refs",
    "fetch_bundle",
    "git_names",
    "git_path",
    "git_text",
    "ignored_files",
    "is_ancestor",
    "nested_repos",
    "run_git",
    "snapshot_repo",
    "submodules",
    "verify_bundle",
    "worktrees",
    "write_bundle",
]
