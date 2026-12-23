"""Write the filtered tree as one commit on the merge-base and point the member's WIP ref at it."""

import re
from pathlib import Path

from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.repos import LinkedRepo
from signal_rooms.code.snapshot.errors import SnapshotError
from signal_rooms.code.snapshot.tree import build_filtered_tree
from signal_rooms.code.snapshot.types import Skipped, Snapshot

SIGNAL_REF_PREFIX = "refs/signal/"
WIP_REF_PREFIX = "refs/signal/wip/"
# The identity fingerprint shape: 8 groups of 4 base32 characters.
_FINGERPRINT = re.compile(r"[A-Z2-7]{4}(-[A-Z2-7]{4}){7}")
WIP_MESSAGE = "Signal WIP snapshot"
# The member's own name and email never leave in the commit.
_WIP_IDENTITY = {
    "GIT_AUTHOR_NAME": "Signal WIP",
    "GIT_AUTHOR_EMAIL": "wip@signal.invalid",
    "GIT_COMMITTER_NAME": "Signal WIP",
    "GIT_COMMITTER_EMAIL": "wip@signal.invalid",
}


def wip_ref(fingerprint: str) -> str:
    """The ref a member's snapshot lives in: `refs/signal/wip/<fingerprint>`.

    Raises:
        SnapshotError: The fingerprint isn't the identity fingerprint shape or git refuses the name.
    """
    ref = f"{WIP_REF_PREFIX}{fingerprint}"
    if not _FINGERPRINT.fullmatch(fingerprint):
        raise SnapshotError("the fingerprint isn't a valid identity fingerprint")
    try:
        run_git(Path("."), ["check-ref-format", ref])  # needs no repo
    except GitError as error:
        raise SnapshotError(f"{ref} isn't a valid ref name") from error
    return ref


def _previous(root: Path, ref: str) -> tuple[str, str] | None:
    """(tree, parents) of the commit `ref` points at, or None when there is none."""
    try:
        tree, _, parents = run_git(root, ["log", "-1", "--format=%T %P", ref]).partition(" ")
    except GitError:
        return None
    return tree, parents


def _checked_ref(ref: str) -> str:
    """`ref` if it lives under refs/signal/ and git accepts the name, else a SnapshotError."""
    if not ref.startswith(SIGNAL_REF_PREFIX):
        raise SnapshotError(f"a snapshot ref must start with {SIGNAL_REF_PREFIX}")
    try:
        run_git(Path("."), ["check-ref-format", ref])  # needs no repo
    except GitError as error:
        raise SnapshotError(f"{ref} isn't a valid ref name") from error
    return ref


def build_snapshot(
    repo: LinkedRepo, fingerprint: str, upstream: str | None = None, *, ref: str | None = None
) -> Snapshot | Skipped:
    """Build the member's WIP snapshot and store it in `refs/signal/wip/<fingerprint>`.

    One commit whose only parent is the merge-base. The member's index, working tree, stash and
    other refs are untouched and no hook runs. Skipped when nothing changed since the last
    snapshot; a cleared WIP (back to the base) is still written when a snapshot exists, so
    peers see it gone.

    Args:
        repo: The linked repo with its sharing rules.
        fingerprint: The member's identity fingerprint (names the ref).
        upstream: A full commit id to use instead of the remote's main.
        ref: Store the commit here instead (must start with `refs/signal/`); the unchanged
            check reads it too. For rebuilds, so the own WIP ref never moves to an older base.

    Raises:
        SnapshotError: Bad fingerprint, ref or input, or any git failure, in words.
    """
    own_ref = wip_ref(fingerprint)
    ref = own_ref if ref is None else _checked_ref(ref)
    filtered = build_filtered_tree(repo, upstream)
    if isinstance(filtered, Skipped):
        return filtered
    root = Path(repo.path)
    try:
        previous = _previous(root, ref)
        if previous == (filtered.tree, filtered.base):
            return Skipped("unchanged")
        base_tree = run_git(root, ["rev-parse", f"{filtered.base}^{{tree}}"])
        if previous is None and filtered.tree == base_tree:
            return Skipped("nothing to share")
        args = [
            "commit-tree",
            filtered.tree,
            "-p",
            filtered.base,
            "--no-gpg-sign",
            "-m",
            WIP_MESSAGE,
        ]
        commit = run_git(root, args, env=_WIP_IDENTITY)
        run_git(root, ["update-ref", ref, commit])
    except GitError as error:
        raise SnapshotError(str(error)) from error
    return Snapshot(commit, filtered.base, filtered.tree, ref, filtered.branch)
