"""Who is typing: what members told us (TypingState) and what we told them (OwnTyping).

Part of presence/. Both live in memory only; typing is never stored.
"""

import threading
import time
from collections.abc import Callable

EXPIRES_S = 5.0  # a member stops showing as typing this long after their last frame
RESEND_S = 2.0  # we repeat "typing" at most this often per room


class TypingState:
    """Members' typing, one entry per (room, key). Thread-safe; its lock is a leaf."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: dict[tuple[str, str], tuple[float, float]] = {}  # -> (started, last frame)

    def set(self, room_id: str, key: str, typing: bool) -> None:
        """Record that `key` is (or stopped) typing in the room."""
        with self._lock:
            now = self._clock()
            if not typing:
                self._entries.pop((room_id, key), None)
                return
            old = self._entries.get((room_id, key))
            started = old[0] if old and now - old[1] < EXPIRES_S else now
            self._entries[room_id, key] = (started, now)

    def typing_in(self, room_id: str) -> list[str]:
        """The keys typing in the room, the one who started first leading; expired ones go."""
        with self._lock:
            now = self._clock()
            self._entries = {k: v for k, v in self._entries.items() if now - v[1] < EXPIRES_S}
            found = sorted((v[0], k[1]) for k, v in self._entries.items() if k[0] == room_id)
            return [key for _, key in found]


class OwnTyping:
    """When we last said "typing" per room. Not locked: the service holds its own lock."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._sent: dict[str, float] = {}  # room -> last "typing"; kept after a stop
        self._shown: set[str] = set()  # rooms we said "typing" in and haven't stopped

    def is_due(self, room_id: str) -> bool:
        """Whether "typing" may be sent for the room again."""
        return self._clock() - self._sent.get(room_id, float("-inf")) >= RESEND_S

    def sent(self, room_id: str) -> None:
        """A "typing" frame for the room just went out."""
        self._sent[room_id] = self._clock()
        self._shown.add(room_id)

    def stop(self, room_id: str) -> bool:
        """We stopped; True when others still show us typing, so a stop must be sent."""
        if room_id not in self._shown:
            return False
        self._shown.discard(room_id)
        return self._clock() - self._sent[room_id] < EXPIRES_S

    def rooms(self) -> list[str]:
        """Rooms we have said "typing" in and not stopped."""
        return list(self._shown)
