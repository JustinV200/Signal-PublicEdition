"""PresenceTracker: who is online and when each node was last seen. Memory only.

Part of presence/. A node is online when we heard from it recently (a presence, typing or receipt
frame, or an answer to one of ours). Online uses a monotonic clock, so a wall-clock jump can't
flip it; "last seen" is wall time, because people read it.
"""

import threading
import time
from collections.abc import Callable, Collection, Mapping

OFFLINE_AFTER_S = 45


class PresenceTracker:
    """Thread-safe. Its lock is a leaf: nothing else is called while it is held."""

    def __init__(
        self, clock: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time
    ) -> None:
        """`clock` decides who is online; `wall` stamps last seen."""
        self._clock, self._wall = clock, wall
        self._lock = threading.Lock()
        # node -> (monotonic time heard, or None when offline; unix time last seen)
        self._seen: dict[str, tuple[float | None, int]] = {}

    def heard(self, node: str) -> None:
        """`node` reached us or answered us: it is online now."""
        with self._lock:
            self._seen[node] = (self._clock(), int(self._wall()))

    def said_goodbye(self, node: str) -> None:
        """`node` is shutting down: offline at once, last seen now."""
        with self._lock:
            self._seen[node] = (None, int(self._wall()))

    def is_online(self, node: str) -> bool:
        """Whether we heard from `node` less than OFFLINE_AFTER_S ago."""
        with self._lock:
            heard = self._seen.get(node, (None, 0))[0]
            return heard is not None and self._clock() - heard < OFFLINE_AFTER_S

    def last_seen(self, node: str) -> int | None:
        """Unix seconds we last heard from `node`, or None if never."""
        with self._lock:
            entry = self._seen.get(node)
            return entry[1] if entry else None

    def load(self, seen: Mapping[str, int]) -> None:
        """Restore stored last-seen times; a loaded node is never online."""
        with self._lock:
            for node, when in seen.items():
                self._seen.setdefault(node, (None, when))

    def snapshot(self, nodes: Collection[str]) -> dict[str, int]:
        """Last seen of each of `nodes` we know; every other node is forgotten."""
        with self._lock:
            self._seen = {n: e for n, e in self._seen.items() if n in nodes}
            return {n: e[1] for n, e in self._seen.items()}
