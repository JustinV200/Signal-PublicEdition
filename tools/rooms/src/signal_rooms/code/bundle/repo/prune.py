"""Delete the refs of peers who may no longer share (kicked, left, below full trust)."""

from pathlib import Path

from signal_rooms.code.bundle.repo.store import PEER_PREFIX, REBUILD_PREFIX
from signal_rooms.code.git import run_git
from signal_rooms.code.repos import LinkedRepo


def prune_peer_refs(repo: LinkedRepo, allowed: frozenset[str]) -> list[str]:
    """Delete every peer or rebuild ref whose fingerprint isn't in `allowed`; returns the names.

    Raises:
        GitError: git failed (from run_git).
    """
    root = Path(repo.path)
    listing = run_git(root, ["for-each-ref", "--format=%(refname)", PEER_PREFIX, REBUILD_PREFIX])
    deleted: list[str] = []
    for name in listing.splitlines():
        prefix = PEER_PREFIX if name.startswith(PEER_PREFIX) else REBUILD_PREFIX
        fingerprint = name[len(prefix) :].split("/", 1)[0]  # the segment right after the prefix
        if fingerprint not in allowed:
            run_git(root, ["update-ref", "-d", name])
            deleted.append(name)
    return deleted
