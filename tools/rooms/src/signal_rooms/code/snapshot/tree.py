"""Build the filtered tree in a throwaway index so the member's own index is never touched."""

import logging
import tempfile
from pathlib import Path

from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.repos import LinkedRepo
from signal_rooms.code.snapshot.base import check_checkout, find_base
from signal_rooms.code.snapshot.errors import SnapshotError
from signal_rooms.code.snapshot.paths import changed_paths, hidden_paths, unshared_paths
from signal_rooms.code.snapshot.types import FilteredTree, Skipped
from signal_rooms.files import path_key

_log = logging.getLogger(__name__)
ADD_TIMEOUT_S = 120  # staging a big untracked tree can take a while


def _reset_paths(
    root: Path, commit: str, paths: list[str], scratch: Path, env: dict[str, str]
) -> None:
    """Set each path to its version in `commit` in the temp index (dropped if it isn't there)."""
    if not paths:
        return
    listing = scratch / "unshared.lst"
    listing.write_bytes("".join(f"{path}\0" for path in paths).encode("utf-8"))
    # Literal pathspecs: a file named like a glob or magic pathspec must match only itself.
    literal = {**env, "GIT_LITERAL_PATHSPECS": "1"}
    args = ["reset", "-q", commit, f"--pathspec-from-file={listing}", "--pathspec-file-nul"]
    run_git(root, args, env=literal)


def _hide_local_copies(top: Path, scratch: Path, env: dict[str, str]) -> frozenset[str]:
    """Put each hidden path (see `hidden_paths`) back to its HEAD version in the temp index.

    Only the uncommitted copy is the member's to keep: committed work goes out, subject to the
    sharing rules applied afterwards. Returns every hidden path's key, changed or not.
    """
    hidden = hidden_paths(top, env)
    # Only the changed ones: resetting thousands of flagged files would outlast git's timeout.
    local = [path for path, _ in changed_paths(top, "HEAD", env) if path_key(path) in hidden]
    for path in local:
        _log.info("snapshot: the uncommitted copy of %s is kept local", path)
    _reset_paths(top, "HEAD", local, scratch, env)
    return hidden


def build_filtered_tree(repo: LinkedRepo, upstream: str | None = None) -> FilteredTree | Skipped:
    """The member's work, minus whatever may not leave, as one tree on top of the merge-base.

    Stages HEAD plus tracked changes and untracked, non-ignored files into a temp index
    (`git add` runs the member's own clean filters, as their own add would: this is their
    own clone), puts hidden paths back to HEAD, then resets every unshared path to its base
    version.

    Args:
        repo: The linked repo with its sharing rules.
        upstream: A full commit id to use instead of the remote's main.

    Returns:
        The tree, or `Skipped` (sharing off, branch not shared, no commits yet).

    Raises:
        SnapshotError: Any git failure or unsafe input, in words.
    """
    checked = check_checkout(repo)
    if isinstance(checked, Skipped):
        return checked
    top, branch = checked
    base = find_base(repo, upstream)
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch_name:
            scratch = Path(scratch_name)
            # splitIndex off: a split temp index would write .git/sharedindex.<sha> files.
            env = {
                "GIT_INDEX_FILE": str(scratch / "index"),
                "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": "core.splitIndex",
                "GIT_CONFIG_VALUE_0": "false",
            }
            run_git(top, ["read-tree", "HEAD"], env=env)
            run_git(top, ["add", "-A"], timeout_s=ADD_TIMEOUT_S, env=env)
            hidden = _hide_local_copies(top, scratch, env)
            held = unshared_paths(repo, top, branch, base, env)
            _reset_paths(top, base, held, scratch, env)
            tree = run_git(top, ["write-tree"], env=env)
            return FilteredTree(tree, base, branch, hidden, bool(held or hidden))
    except GitError as error:
        raise SnapshotError(str(error)) from error
