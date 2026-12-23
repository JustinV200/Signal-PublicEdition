"""Which rooms a page is looking at right now; only those are polled closely."""

from collections.abc import Callable

LEASE_S = 45.0
MAX_LEASES = 8


class RoomLeases:
    """Up to MAX_LEASES rooms, each held for LEASE_S after its last renewal."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._renewed: dict[str, float] = {}  # oldest renewal first

    def renew(self, room: str) -> None:
        """Hold `room`; past MAX_LEASES the one renewed longest ago is ended."""
        self.end(room)  # so it moves to the end
        self._renewed[room] = self._clock()
        while len(self._renewed) > MAX_LEASES:
            self.end(next(iter(self._renewed)))

    def active(self) -> tuple[str, ...]:
        """The rooms still held, the one renewed longest ago first."""
        now = self._clock()
        self._renewed = {room: at for room, at in self._renewed.items() if now - at < LEASE_S}
        return tuple(self._renewed)

    def end(self, room: str) -> None:
        """Stop holding `room` (fine if it isn't held)."""
        self._renewed.pop(room, None)
