"""When a member was last active on a repo, which decides whether their intent is still live.

Part of events/sources. In Full trust with the repo linked here, it is the commit time of their
WIP snapshot; otherwise the newest time on their room items.
"""

from collections.abc import Callable
from functools import cache
from pathlib import Path

from signal_rooms.code.bundle.repo import peer_ref
from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.repos import RepoError, load_links
from signal_rooms.code.snapshot import wip_ref
from signal_rooms.identity import fingerprint
from signal_rooms.log.rules import RoomState, effective_mode
from signal_rooms.signing import SignedRecord

_ITEM_TYPES = ("intent", "chat", "agent", "file_version")
_GIT_TIMEOUT_S = 3  # one `git log` of one ref; a slow repo must not stall every room


def activity_lookup(
    state_dir: Path,
    room_id: str,
    state: RoomState,
    own_key: str,
    accepted: Callable[[str], list[tuple[SignedRecord, dict]]],
) -> Callable[[str, str], int | None]:
    """The `last_activity(author, repo_id)` callable for one pass over one room (cached)."""

    @cache
    def paths() -> dict[str, str]:
        """Repo id -> local clone, read once per pass."""
        if effective_mode(state, own_key) != "full_trust":
            return {}
        try:
            return {repo.id: repo.path for repo in load_links(state_dir, room_id)}
        except RepoError:
            return {}

    @cache
    def wip_time(author: str, repo_id: str) -> int | None:
        if repo_id not in paths():
            return None
        try:
            fp = fingerprint(bytes.fromhex(author))
            ref = wip_ref(fp) if author == own_key else peer_ref(fp)
            args = ["log", "-1", "--format=%ct", ref, "--"]
            return int(run_git(Path(paths()[repo_id]), args, _GIT_TIMEOUT_S))
        except (GitError, ValueError):
            return None  # no snapshot yet, or an unreadable repo: fall back to item times

    @cache
    def item_times() -> dict[str, int]:
        """Each member's newest item time."""
        newest: dict[str, int] = {}
        for item_type in _ITEM_TYPES:
            for record, _ in accepted(item_type):
                newest[record.author] = max(newest.get(record.author, 0), record.body["ts"])
        return newest

    return lambda author, repo_id: wip_time(author, repo_id) or item_times().get(author)
