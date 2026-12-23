"""Reading WIP snapshots out of a clone: resolve a ref, list what it changed, find the peers."""

import logging
from pathlib import Path

from signal_rooms.code.conflicts.model import ConflictError, WipSide
from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.snapshot import SnapshotError, wip_ref

logger = logging.getLogger(__name__)

PEER_PREFIX = "refs/signal/peers/"
PEER_SUFFIX = "/wip"


def resolve_commit(root: Path, name: str) -> str | None:
    """The commit id `name` points at, or None when it isn't a commit here."""
    try:
        return run_git(root, ["rev-parse", "-q", "--verify", f"{name}^{{commit}}"])
    except GitError:
        return None


def load_side(root: Path, member: str, commit: str) -> WipSide:
    """A snapshot and the paths it changed against its one parent.

    Raises:
        ConflictError: Not a one-parent commit, or git can't read it (for example a missing
            parent object).
    """
    try:
        parents = run_git(root, ["rev-list", "--parents", "-n1", commit]).split()[1:]
        if len(parents) != 1:
            raise ConflictError(f"{commit[:12]} isn't a one-parent WIP snapshot")
        # diff-tree is plumbing (no diff config); --no-renames counts old and new names.
        out = run_git(
            root, ["diff-tree", "-r", "--name-only", "--no-renames", "-z", parents[0], commit]
        )
    except GitError as error:
        raise ConflictError(f"can't read WIP snapshot {commit[:12]}: {error}") from error
    return WipSide(member, commit, frozenset(path for path in out.split("\0") if path))


def peer_fingerprints(root: Path) -> list[str]:
    """Sorted fingerprints of the peers that have a `refs/signal/peers/<fp>/wip` ref.

    Any other ref under `refs/signal/peers/` is skipped with a warning in the log.
    """
    refs = run_git(root, ["for-each-ref", "--format=%(refname)", PEER_PREFIX]).splitlines()
    found = []
    for ref in refs:
        fingerprint = _fingerprint_of(ref)
        if fingerprint is None:
            logger.warning("skipping unexpected ref %s", ref)
        else:
            found.append(fingerprint)
    return sorted(found)


def _fingerprint_of(ref: str) -> str | None:
    """The fingerprint in `refs/signal/peers/<fp>/wip`, or None for any other shape."""
    if not (ref.startswith(PEER_PREFIX) and ref.endswith(PEER_SUFFIX)):
        return None
    fingerprint = ref[len(PEER_PREFIX) : -len(PEER_SUFFIX)]
    try:
        wip_ref(fingerprint)  # U34's fingerprint check
    except SnapshotError:
        return None
    return fingerprint
