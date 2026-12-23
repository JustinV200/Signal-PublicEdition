"""The wip_peers read: each member's work-in-progress ref in the linked clones.

Part of mcp/. Read-only git (for-each-ref and a name-only diff, hooks off). File names come from
other members, so the caller frames them.
"""

import logging
from collections.abc import Collection
from pathlib import Path

from signal_rooms.code.bundle.repo import peer_ref
from signal_rooms.code.git import GitError, run_git

log = logging.getLogger(__name__)

MAX_FILES = 200


def peer_work(repos: list[dict], members: Collection[str]) -> list[dict]:
    """One row per room member with a WIP ref in one of `repos` (the /code/repos/list rows).

    Args:
        repos: Linked repos with `id` and `path`.
        members: The fingerprints of this room's members; a clone shared with another room also
            holds that room's refs, which are left out.

    Returns:
        `{"member", "repo", "path", "ref", "at", "files"}` rows; `files` is None when git can't
        say (no common base).
    """
    rows = []
    for repo in repos:
        root = Path(repo["path"])
        try:
            listed = run_git(
                root,
                ["for-each-ref", "--format=%(refname) %(committerdate:unix)", "refs/signal/peers/"],
            )
        except GitError as error:
            log.warning("wip_peers: %s", error)
            continue
        refs = dict(line.split(" ", 1) for line in listed.splitlines())
        for member in sorted(members):
            ref = peer_ref(member)
            if ref in refs:
                rows.append(
                    {
                        "member": member,
                        "repo": repo["id"],
                        "path": repo["path"],
                        "ref": ref,
                        "at": int(refs[ref]),
                        "files": _changed(root, ref),
                    }
                )
    return rows


def _changed(root: Path, ref: str) -> list[str] | None:
    """The files `ref` changes since its merge base with HEAD, at most MAX_FILES."""
    try:
        names = run_git(root, ["diff", "--name-only", "--no-renames", "-z", f"HEAD...{ref}", "--"])
    except GitError as error:
        log.warning("wip_peers: %s", error)
        return None
    return [name for name in names.split("\0") if name][:MAX_FILES]
