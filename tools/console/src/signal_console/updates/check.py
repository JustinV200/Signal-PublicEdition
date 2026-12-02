"""Check for an update without touching the working tree or the index (spec 7.2).

Refuses on a checkout it can't safely update, fetches `upstream main` from the
fixed public URL, counts commits each way, and test-merges with
`git merge-tree --write-tree`. Uncommitted edits are included by building a
throwaway commit from the working tree through a temporary index, so the test
matches what apply will merge.
"""

import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from signal_console.updates.gitops import Git, GitError, GitMissing
from signal_console.updates.state import AVAILABLE, BLOCKED, ERROR, NEEDS_CLAUDE, UP_TO_DATE

# The public edition every public clone updates from. Never taken from a request (spec 13).
UPSTREAM_URL = "https://github.com/JustinV200/Signal-PublicEdition.git"
UPSTREAM_REMOTE = "upstream"
UPSTREAM_BRANCH = "main"
UPSTREAM_REF = f"{UPSTREAM_REMOTE}/{UPSTREAM_BRANCH}"
# `merge-tree --write-tree` arrived in git 2.38.
MIN_GIT_VERSION = (2, 38)
# Files git leaves while a merge, rebase, cherry-pick or revert is half done.
_IN_PROGRESS_MARKERS = (
    "MERGE_HEAD",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "rebase-merge",
    "rebase-apply",
)


def run_check(git: Git, upstream_url: str = UPSTREAM_URL) -> dict[str, Any]:
    """Check the checkout against upstream.

    Args:
        git: Runs git in the checkout.
        upstream_url: Where `upstream` must point (tests pass a local bare repo).

    Returns:
        The check fields of the state: state, behind, ahead, dirty, conflicts,
        checked_at, message. `error` (fetch failed) carries only state and message,
        so the caller keeps the last good counts.
    """
    checked_at = datetime.now(UTC).isoformat(timespec="seconds")
    try:
        refusal = _refusal(git, upstream_url)
        if refusal is not None:
            return {"state": BLOCKED, "message": refusal, "checked_at": checked_at}
        fetch = git.run("fetch", "--no-tags", UPSTREAM_REMOTE, UPSTREAM_BRANCH)
        if fetch.returncode != 0:
            return {"state": ERROR, "message": "Couldn't reach GitHub.", "checked_at": checked_at}
        return {**_compare(git), "checked_at": checked_at}
    except GitMissing as error:
        return {
            "state": BLOCKED,
            "message": f"{error}; updates need git.",
            "checked_at": checked_at,
        }
    except GitError as error:
        return {"state": ERROR, "message": str(error), "checked_at": checked_at}


def _refusal(git: Git, upstream_url: str) -> str | None:
    """Why this checkout can't be checked, or None when it can (ensures `upstream` too)."""
    version_words = _version_refusal(git)
    if version_words:
        return version_words
    if git.out_or_empty("rev-parse", "--show-toplevel") == "":
        return "Not a git clone, so it can't update itself (was it downloaded as a zip?)."
    git_dir = Path(git.out("rev-parse", "--absolute-git-dir"))
    if any((git_dir / marker).exists() for marker in _IN_PROGRESS_MARKERS):
        return "A merge, rebase or cherry-pick is in progress; finish or abort it first."
    branch = git.out_or_empty("symbolic-ref", "--short", "-q", "HEAD")
    if branch != UPSTREAM_BRANCH:
        where = f"on branch {branch}" if branch else "on a detached HEAD"
        return f"The checkout is {where}; updates run only on main."
    return _ensure_upstream(git, upstream_url)


def _version_refusal(git: Git) -> str | None:
    match = re.search(r"(\d+)\.(\d+)", git.out("--version"))
    if match is None or (int(match[1]), int(match[2])) < MIN_GIT_VERSION:
        needed = ".".join(map(str, MIN_GIT_VERSION))
        return f"Updates need git {needed} or newer; install a newer git."
    return None


def _ensure_upstream(git: Git, upstream_url: str) -> str | None:
    """Add `upstream` when missing; refuse when the user pointed it somewhere else."""
    current = git.out_or_empty("remote", "get-url", UPSTREAM_REMOTE)
    if not current:
        git.out("remote", "add", UPSTREAM_REMOTE, upstream_url)
        return None
    if current != upstream_url:
        # Their own remote: never repointed behind their back.
        return (
            f"The git remote 'upstream' points at {current}, not {upstream_url}. "
            f"Run: git remote set-url upstream {upstream_url}"
        )
    return None


def _compare(git: Git) -> dict[str, Any]:
    """Counts, dirtiness and the test-merge, once upstream/main is fetched."""
    counts = git.out("rev-list", "--left-right", "--count", f"HEAD...{UPSTREAM_REF}").split()
    ahead, behind = int(counts[0]), int(counts[1])
    dirty = git.is_dirty()
    fields: dict[str, Any] = {"behind": behind, "ahead": ahead, "dirty": dirty, "conflicts": []}
    if behind == 0:
        return {**fields, "state": UP_TO_DATE, "message": "Up to date."}
    ours = _working_tree_commit(git) if dirty else "HEAD"
    conflicts = merge_conflicts(git, ours, UPSTREAM_REF)
    if conflicts:
        message = f"{len(conflicts)} file(s) clash with the update; Claude can merge them."
        return {**fields, "state": NEEDS_CLAUDE, "conflicts": conflicts, "message": message}
    return {**fields, "state": AVAILABLE, "message": f"Update available: {behind} new commit(s)."}


def merge_conflicts(git: Git, ours: str, theirs: str) -> list[str]:
    """The paths that would conflict merging `theirs` into `ours` (empty when clean).

    Raises:
        GitError: merge-tree failed for another reason (e.g. unrelated histories).
    """
    result = git.run("merge-tree", "--write-tree", "--name-only", "--no-messages", ours, theirs)
    if result.returncode not in (0, 1):
        raise GitError(f"git merge-tree failed: {result.stderr.strip()}")
    # Output: the merged tree's id, then one conflicted path per line.
    return [line for line in result.stdout.splitlines()[1:] if line]


def _working_tree_commit(git: Git) -> str:
    """A throwaway commit of the working tree on top of HEAD, made via a temporary index.

    The real index and the working tree are untouched; the commit is referenced by
    nothing, so git's garbage collection drops it later.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        env = {"GIT_INDEX_FILE": str(Path(temp_dir) / "index")}
        git.out("read-tree", "HEAD", env=env)
        git.out("add", "-A", env=env)
        tree = git.out("write-tree", env=env)
    identity = git.identity_flags()
    return git.out(*identity, "commit-tree", tree, "-p", "HEAD", "-m", "update check")
