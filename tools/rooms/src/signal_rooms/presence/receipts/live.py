"""LiveMarks: sends our read marks live, at most one per (room, thread) every LIVE_EVERY_S.

Part of presence/receipts. Reading down a thread moves the mark once per message, and a peer's
guard would throttle that many frames (and our sync with them). So a mark that comes too soon is
held, a newer one replaces it, and a later flush sends it.
"""

import threading
import time
from collections.abc import Callable

from signal_rooms.presence.receipts.marks import Mark

# just under the 1 s tick, so a held mark leaves on the next tick rather than the one after
LIVE_EVERY_S = 0.9


class LiveMarks:
    """`lock` is the service's, so the receipts switch orders against sends."""

    def __init__(
        self,
        lock: threading.Lock,
        nodes_of: Callable[[str], list[str]],
        put: Callable[[str, str, Mark], None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """`nodes_of(room)` takes the room's lock; `put(node, room, mark)` must not block."""
        self._lock, self._nodes_of, self._put, self._clock = lock, nodes_of, put, clock
        self._held: dict[tuple[str, str], Mark] = {}  # (room, thread) -> newest unsent mark
        self._sent: dict[tuple[str, str], float] = {}  # (room, thread) -> last send

    def hold(self, room_id: str, mark: Mark) -> None:
        """Queue the mark for the next flush. The caller holds the lock."""
        self._held[room_id, mark.thread] = mark

    def clear(self) -> None:
        """Drop everything held (receipts were turned off). The caller holds the lock."""
        self._held.clear()

    def _is_due(self, slot: tuple[str, str]) -> bool:
        return self._clock() - self._sent.get(slot, float("-inf")) >= LIVE_EVERY_S

    def flush(self) -> None:
        """Send every held mark that is due. Call with no presence lock held."""
        with self._lock:
            rooms = {room for room, thread in self._held if self._is_due((room, thread))}
        for room_id in rooms:
            nodes = self._nodes_of(room_id)  # before the lock: it takes the room's
            with self._lock:
                due = [s for s in self._held if s[0] == room_id and self._is_due(s)]
                for slot in due:
                    mark = self._held.pop(slot)
                    self._sent[slot] = self._clock()
                    for node in nodes:
                        self._put(node, room_id, mark)
