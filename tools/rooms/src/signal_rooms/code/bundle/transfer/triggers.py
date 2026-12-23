"""When to snapshot a repo: every 3 minutes, on our own intent, on a push, or when nudged.

Part of code/bundle/transfer. The first time a room or repo is seen, its intent and remote refs
are only recorded (so a restart doesn't count as an event). Runs on the WIP service's thread;
`nudge` may come from any thread.
"""

from pathlib import Path

from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.repos import LinkedRepo
from signal_rooms.sync import OpenRoom

SNAPSHOT_EVERY_S = 180
_NEVER = float("-inf")
_INTENT_LOOKAHEAD = 64


class Triggers:
    """Decides which of a room's repos are due for a snapshot now."""

    def __init__(self) -> None:
        self._last_attempt: dict[tuple[str, str], float] = {}
        self._own_aseq: dict[str, int] = {}  # room -> our last item's aseq at the last tick
        self._remote_refs: dict[tuple[str, str], str] = {}  # (room, repo) -> remote-tracking refs
        self._nudged: set[str] = set()

    def nudge(self, room_id: str) -> None:
        """Snapshot this room's repos at the next tick (for U25 and others)."""
        self._nudged.add(room_id)

    def due(self, room: OpenRoom, repos: list[LinkedRepo], now: float) -> list[LinkedRepo]:
        """The repos to snapshot now; they are marked as attempted at `now`."""
        forced = room.room_id in self._nudged
        self._nudged.discard(room.room_id)
        event = forced or self._intent_posted(room)
        due = []
        for repo in repos:
            key = (room.room_id, repo.id)
            pushed = self._remote_moved(key, repo)  # always run, so the refs are recorded
            timer = now - self._last_attempt.get(key, _NEVER) >= SNAPSHOT_EVERY_S
            if event or pushed or timer:
                self._last_attempt[key] = now
                due.append(repo)
        return due

    def _intent_posted(self, room: OpenRoom) -> bool:
        """Whether we posted an intent item since the last call."""
        with room.lock:
            head = room.own_item_head()
            top = head[0]["aseq"] if head else 0
            last = self._own_aseq.get(room.room_id)
            self._own_aseq[room.room_id] = top
            if last is None or top <= last:
                return False
            fresh = room.items.store.after(room.own_key, last, _INTENT_LOOKAHEAD)
        return any(bundle["record"]["body"]["type"] == "intent" for bundle in fresh)

    def _remote_moved(self, key: tuple[str, str], repo: LinkedRepo) -> bool:
        """Whether the remote-tracking refs changed since the last call (a push or a fetch)."""
        args = [
            "for-each-ref",
            "--format=%(objectname) %(refname)",
            f"refs/remotes/{repo.remote_name}/",
        ]
        try:
            refs = run_git(Path(repo.path), args)
        except GitError:
            return False
        last = self._remote_refs.get(key)
        self._remote_refs[key] = refs
        return last is not None and last != refs
