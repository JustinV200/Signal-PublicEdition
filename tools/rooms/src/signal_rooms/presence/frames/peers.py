"""Which nodes presence frames go to, and when each is due its next heartbeat.

Part of presence/frames. Only members of live rooms we have fully joined are ever sent
anything. This reads the sync engine and never the ticker's internals; its backoff is its own.
"""

import threading
import time
from collections.abc import Callable, Collection

from signal_rooms.sync import OpenRoom, PeerKind, SyncEngine

HEARTBEAT_S = 15.0
BACKOFF_CAP_S = 60.0  # after a failed send: 15 s, 30 s, then 60 s


def live_room(engine: SyncEngine, room_id: str) -> OpenRoom | None:
    """The room, if frames and items may leave for it (join complete, member, not ended).

    Takes the room's lock: call it with no presence lock held.
    """
    room = engine.rooms.get(room_id)
    if room is None or room.index_status != "member" or not room.content_open():
        return None
    return room


def member_nodes(engine: SyncEngine, room: OpenRoom) -> list[str]:
    """The nodes of the room's other members that aren't blocked."""
    return [p.node for p in engine.targets(room) if p.kind is PeerKind.MEMBER]


def heartbeat_nodes(engine: SyncEngine) -> list[str]:
    """Every member node of every live room, each once."""
    nodes: dict[str, None] = {}
    for room in engine.rooms.all(dms=True):
        if live_room(engine, room.room_id) is not None:
            nodes.update(dict.fromkeys(member_nodes(engine, room)))
    return list(nodes)


def known_member_nodes(engine: SyncEngine) -> set[str]:
    """Every member node of any open room (whose last-seen time is worth keeping)."""
    return {
        p.node
        for room in engine.rooms.all(dms=True)
        for p in room.peers.values()
        if p.kind is PeerKind.MEMBER and p.node != engine.own_node
    }


class Heartbeats:
    """Per-node heartbeat schedule with backoff. Thread-safe; its lock is a leaf."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._next: dict[str, float] = {}
        self._fails: dict[str, int] = {}

    def due(self, nodes: Collection[str]) -> list[str]:
        """Those of `nodes` to send a heartbeat now; each is then due again in HEARTBEAT_S."""
        with self._lock:
            now = self._clock()
            found = [n for n in nodes if now >= self._next.get(n, float("-inf"))]
            self._next.update(dict.fromkeys(found, now + HEARTBEAT_S))
            return found

    def failed(self, node: str) -> None:
        """A send to `node` failed: wait longer each time, up to BACKOFF_CAP_S."""
        with self._lock:
            fails = self._fails[node] = self._fails.get(node, 0) + 1
            wait = min(HEARTBEAT_S * 2 ** min(fails - 1, 8), BACKOFF_CAP_S)
            self._next[node] = self._clock() + wait

    def answered(self, node: str) -> None:
        """`node` answered or reached us: back to the normal pace."""
        with self._lock:
            if self._fails.pop(node, None):
                self._next[node] = min(self._next[node], self._clock() + HEARTBEAT_S)
