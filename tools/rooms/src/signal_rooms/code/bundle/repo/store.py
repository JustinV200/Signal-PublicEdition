"""Receiver side: put a peer's bundle in `refs/signal/peers/<fingerprint>/wip` and nothing else.

Part of code/bundle/repo. Only objects and that one ref are written: the index, working tree,
HEAD and every other ref stay as they are, and hooks are off because every call goes through
`run_git`. The fetch is by object id, so no name inside the bundle is ever used. A bundle that
isn't one commit on its base is refused and its ref deleted.
"""

from pathlib import Path

from signal_rooms.code.bundle.model import BundleError, Offer
from signal_rooms.code.bundle.repo.header import check_header, read_header
from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.repos import LinkedRepo
from signal_rooms.code.snapshot import SnapshotError, wip_ref

PEER_PREFIX = "refs/signal/peers/"
REBUILD_PREFIX = "refs/signal/rebuild/"
FETCH_TIMEOUT_S = 120


def _checked(fingerprint: str) -> str:
    """The fingerprint if it has the identity shape (so it can't break out of the ref)."""
    try:
        wip_ref(fingerprint)
    except SnapshotError as error:
        raise BundleError(str(error)) from error
    return fingerprint


def peer_ref(fingerprint: str) -> str:
    """Where a peer's snapshot is kept here.

    Raises:
        BundleError: the fingerprint isn't an identity fingerprint.
    """
    return f"{PEER_PREFIX}{_checked(fingerprint)}/wip"


def rebuild_ref(fingerprint: str) -> str:
    """Where the snapshot rebuilt for a peer's base is kept on the sender.

    Raises:
        BundleError: the fingerprint isn't an identity fingerprint.
    """
    return f"{REBUILD_PREFIX}{_checked(fingerprint)}"


def resolve_ref(root: Path, ref: str) -> str | None:
    """The commit `ref` (or a commit id) points at, or None."""
    try:
        return run_git(root, ["rev-parse", "-q", "--verify", f"{ref}^{{commit}}"])
    except GitError:
        return None


def has_commit(root: Path, commit: str) -> bool:
    """Whether the repo holds this commit object."""
    return resolve_ref(root, commit) is not None


def store_bundle(repo: LinkedRepo, fingerprint: str, offer: Offer, path: Path) -> str:
    """Verify the bundle at `path` against `offer` and store its commit for `fingerprint`.

    Returns:
        The stored commit id.

    Raises:
        BundleError: a bad fingerprint or header, a missing base, a failed fetch, or a bundle
            that isn't exactly one commit on the offered base (its ref is deleted).
    """
    ref = peer_ref(fingerprint)
    check_header(read_header(path), offer)
    root = Path(repo.path)
    absolute = str(path.resolve())
    fetch = [
        *("-c", "fetch.fsckObjects=true", "-c", "gc.auto=0"),
        *("fetch", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules"),
        *("--no-auto-maintenance", "-q", absolute, f"+{offer.commit}:{ref}"),
    ]
    try:
        run_git(root, ["bundle", "verify", "-q", absolute])
        run_git(root, fetch, timeout_s=FETCH_TIMEOUT_S)
        shape = run_git(root, ["rev-list", "--parents", "-n1", offer.commit])
        if shape != f"{offer.commit} {offer.base}":  # a chain, or not a commit
            run_git(root, ["update-ref", "-d", ref, offer.commit])
            raise BundleError("the bundle isn't one commit on its base")
    except GitError as error:
        raise BundleError(f"can't store the bundle: {error}") from error
    return offer.commit
