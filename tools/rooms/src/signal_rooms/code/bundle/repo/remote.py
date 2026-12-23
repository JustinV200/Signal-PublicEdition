"""Fetch the remote so a peer's base commit may arrive (the only network git call here)."""

from pathlib import Path

from signal_rooms.code.bundle.model import BundleError
from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.repos import LinkedRepo

REMOTE_FETCH_TIMEOUT_S = 120


def fetch_remote(repo: LinkedRepo) -> None:
    """`git fetch` the linked remote (no tags, no submodules, no FETCH_HEAD, no maintenance).

    Raises:
        BundleError: the fetch failed or timed out.
    """
    args = [
        *("fetch", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules"),
        *("--no-auto-maintenance", "-q", "--", repo.remote_name),
    ]
    try:
        run_git(Path(repo.path), args, timeout_s=REMOTE_FETCH_TIMEOUT_S)
    except GitError as error:
        raise BundleError(f"can't fetch {repo.remote_name}: {error}") from error
