"""pending_life_paths: the changed, deleted and untracked paths under life/ in the main checkout."""

from dataclasses import dataclass
from pathlib import Path

from claude_sessions.repos.worktrees import WorktreeError, git_result

STATUS_FOLDER = "life/"


@dataclass(frozen=True)
class PendingPath:
    """One pending path.

    Attributes:
        path: Repo-relative, "/"-separated.
        is_deleted: The file is gone from the working tree.
    """

    path: str
    is_deleted: bool


def pending_life_paths(repo: Path) -> list[PendingPath]:
    """Every changed, deleted or untracked path under life/ (ignored files are excluded).

    Reads `git status --porcelain=v1 -z --untracked-files=all -- life/`. A rename
    yields its new path and its old one (as deleted).

    Raises:
        WorktreeError: git fails.
    """
    # --no-optional-locks: a read-only look (a dry run) must not even refresh the index.
    done = git_result(
        repo,
        "--no-optional-locks",
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--",
        STATUS_FOLDER,
    )
    if done.returncode != 0:
        raise WorktreeError(f"git status failed in {repo}: {done.stderr.strip()}")
    # -z entries are "XY path\0"; a rename or copy is followed by one extra "old path\0".
    entries = done.stdout.split("\0")
    pending: list[PendingPath] = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        pending.append(PendingPath(path, "D" in status))
        if "R" in status or "C" in status:
            old = entries[index] if index < len(entries) else ""
            index += 1
            if "R" in status and old:
                pending.append(PendingPath(old, True))
    return pending
