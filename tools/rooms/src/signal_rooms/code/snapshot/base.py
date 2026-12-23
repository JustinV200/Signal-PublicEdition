"""Pre-flight checks and the merge-base: where a snapshot starts and whether to build one at all."""

import re
from pathlib import Path

from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.repos import LinkedRepo, is_branch_shared
from signal_rooms.code.snapshot.errors import SnapshotError
from signal_rooms.code.snapshot.types import Skipped

_COMMIT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
# The remote's main, first that resolves; HEAD follows whatever the remote calls its default.
_REMOTE_MAIN_NAMES = ("HEAD", "main", "master")


def _is_on(root: Path, setting: str) -> bool:
    """True when the repo's git config has the boolean `setting` on."""
    return run_git(root, ["config", "--bool", "--default", "false", setting]) == "true"


def check_checkout(repo: LinkedRepo) -> tuple[Path, str] | Skipped:
    """Decide whether a snapshot may be built; returns (toplevel, branch) or why not.

    Args:
        repo: The linked repo.

    Returns:
        `Skipped` for sharing off, an unshared branch or no commits; else the toplevel folder
        and the branch ("" when HEAD is detached).

    Raises:
        SnapshotError: The path isn't a repo's toplevel, or sparse checkout or
            core.ignoreStat is on.
    """
    if not repo.rules.shared:
        return Skipped("sharing off")
    root = Path(repo.path)
    try:
        top = Path(run_git(root, ["rev-parse", "--show-toplevel"])).resolve()
        if top != root.resolve():
            raise SnapshotError(f"{repo.path} isn't the top folder of a git repo")
        try:
            branch = run_git(root, ["symbolic-ref", "--short", "-q", "HEAD"])
        except GitError:
            branch = ""  # detached HEAD
        if not is_branch_shared(repo, branch):
            return Skipped("branch not shared")
        try:
            run_git(root, ["rev-parse", "-q", "--verify", "HEAD^{commit}"])
        except GitError:
            return Skipped("no commits yet")
        # TODO: support sparse checkouts; a temp index read from HEAD would see every skipped
        # file as deleted, so refuse for now.
        if _is_on(root, "core.sparseCheckout"):
            raise SnapshotError("sparse checkouts aren't supported yet")
        # Git then flags every file it touches --assume-unchanged, the mark we read as "keep
        # this one local": committed and staged work would silently vanish from the snapshot.
        if _is_on(root, "core.ignoreStat"):
            raise SnapshotError("repos with core.ignoreStat turned on aren't supported")
    except GitError as error:
        raise SnapshotError(str(error)) from error
    return top, branch


def remote_main(repo: LinkedRepo) -> str | None:
    """The commit id of the remote's main (first of HEAD, main, master that resolves), or None."""
    root = Path(repo.path)
    for name in _REMOTE_MAIN_NAMES:
        ref = f"refs/remotes/{repo.remote_name}/{name}^{{commit}}"
        try:
            return run_git(root, ["rev-parse", "-q", "--verify", ref])
        except GitError:
            continue
    return None


def find_base(repo: LinkedRepo, upstream: str | None = None) -> str:
    """The merge-base of HEAD and the remote's main (or of `upstream`, a full commit id).

    Never fetches: a remote ref that was never fetched is an error in words.

    Raises:
        SnapshotError: Bad `upstream`, no remote main, or no shared history.
    """
    root = Path(repo.path)
    if upstream is not None and not _COMMIT_ID.fullmatch(upstream):
        raise SnapshotError("upstream must be a full lowercase commit id")
    target = upstream or remote_main(repo)
    if target is None:
        raise SnapshotError(f"no {repo.remote_name}/main yet: fetch the remote first")
    try:
        base = run_git(root, ["merge-base", "HEAD", target])
        # A peer-supplied `upstream` could name a local-only commit; the base must be on the
        # remote or its (maybe excluded) files and commit id would leave inside the snapshot.
        remote_refs = f"refs/remotes/{repo.remote_name}/"
        pushed = run_git(root, ["for-each-ref", "--contains", base, remote_refs])
    except GitError as error:
        raise SnapshotError("this branch shares no history with the remote's main") from error
    if not pushed:
        raise SnapshotError("the base commit isn't on the remote yet: push or fetch first")
    return base
