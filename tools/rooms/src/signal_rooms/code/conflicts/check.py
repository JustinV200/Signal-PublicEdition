"""The conflict check: our WIP against the remote's main and against each peer's WIP."""

import logging
from pathlib import Path

from signal_rooms.code.conflicts.merge import conflicted_paths, objects_dir
from signal_rooms.code.conflicts.model import ConflictError, ConflictWarning, WipSide
from signal_rooms.code.conflicts.sides import (
    PEER_PREFIX,
    PEER_SUFFIX,
    load_side,
    peer_fingerprints,
    resolve_commit,
)
from signal_rooms.code.git import GitError
from signal_rooms.code.repos import LinkedRepo
from signal_rooms.code.snapshot import SnapshotError, wip_ref

logger = logging.getLogger(__name__)


def check_conflicts(repo: LinkedRepo, own_member: str, main: str) -> list[ConflictWarning]:
    """Where our WIP would conflict with main, then with each peer's WIP (nothing is written).

    Args:
        repo: The linked clone.
        own_member: Our fingerprint; our snapshot is `refs/signal/wip/<own_member>`.
        main: A ref name or commit id of the remote's main that the caller already fetched.

    Returns:
        Main's warning first (other=None), then peers in fingerprint order. `[]` when we have
        no WIP snapshot.

    Raises:
        ConflictError: Our own WIP or main can't be checked. A bad peer is skipped, not raised.
    """
    root = Path(repo.path)
    try:
        own_ref = wip_ref(own_member)
    except SnapshotError as error:
        raise ConflictError(str(error)) from error
    if main.startswith("-"):  # no option injection
        raise ConflictError("the main branch name can't start with '-'")
    main_commit = resolve_commit(root, main)
    if main_commit is None:
        raise ConflictError(f"{main} isn't a commit here: fetch the remote first")
    own_commit = resolve_commit(root, own_ref)
    if own_commit is None:
        return []  # no own WIP, so nothing to conflict
    own = load_side(root, own_member, own_commit)
    try:
        objects = objects_dir(root)
        # The check against main already covers each member against upstream.
        shared = conflicted_paths(root, own.commit, main_commit, objects) & own.changed
    except GitError as error:
        raise ConflictError(f"can't check your work against main: {error}") from error
    warnings = [ConflictWarning(repo.id, own_member, None, tuple(sorted(shared)))] if shared else []
    try:
        peers = peer_fingerprints(root)
    except GitError as error:
        raise ConflictError(f"can't list the peers' WIP: {error}") from error
    for fingerprint in peers:
        if fingerprint != own_member and (
            warning := _peer_warning(repo.id, root, own, fingerprint, objects)
        ):
            warnings.append(warning)
    return warnings


def _peer_warning(
    repo_id: str, root: Path, own: WipSide, fingerprint: str, objects: str
) -> ConflictWarning | None:
    """A warning if `own` and the peer both changed a path that conflicts, else None.

    A bad peer is logged and gives None: peer data is untrusted and must not stop the others.
    """
    try:
        commit = resolve_commit(root, f"{PEER_PREFIX}{fingerprint}{PEER_SUFFIX}")
        if commit is None:
            raise ConflictError("the ref isn't a commit")
        peer = load_side(root, fingerprint, commit)
        conflicts = conflicted_paths(root, own.commit, peer.commit, objects)
    except (ConflictError, GitError) as error:
        logger.warning("skipping peer WIP %s: %s", fingerprint, error)
        return None
    # Only paths both members changed against their own base: a different base makes
    # merge-tree report upstream conflicts that aren't between the two members (spec 7.9a).
    # Every reported path is in own.changed, so a peer can't put arbitrary text in a warning.
    shared = conflicts & own.changed & peer.changed
    if not shared:
        return None
    return ConflictWarning(repo_id, own.member, fingerprint, tuple(sorted(shared)))
