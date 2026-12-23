"""Subscription: one reader of the event bus, with its own bounded queue.

The bus offers every event to every subscription without waiting. A
subscription whose queue is full is dropped there and then, so a slow reader
(a stuck console, a dead socket) never holds up a session. Iterating a
subscription yields its snapshot lines first, then live events, until it is
closed or dropped.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterable
from typing import Any

# Put on the queue to wake the reader when the subscription ends.
_END = object()


class Subscription:
    """One subscriber's view of the bus.

    Attributes:
        client: Who subscribed ("console", "voice", "rcs", "other" over IPC,
            or a background service's name).
        is_dropped: True once the bus dropped it for reading too slowly.
        sees_private: Whether private agents' events are offered to it.
    """

    def __init__(
        self,
        client: str,
        snapshot: Iterable[dict[str, Any]],
        max_queued: int,
        on_close: Callable[["Subscription"], None],
    ) -> None:
        """Create a subscription; the bus makes these (see EventBus.subscribe).

        Args:
            client: Who subscribed.
            snapshot: Lines yielded before any live event.
            max_queued: Live events it may hold unread before it is dropped.
            on_close: Called once when it ends, so the bus forgets it.
        """
        self.client = client
        self.is_dropped = False
        self.sees_private = True
        self._snapshot = list(snapshot)
        self._max_queued = max_queued
        self._on_close = on_close
        self._is_closed = False
        # Unbounded so the end marker always fits; offer() enforces max_queued.
        self._queue: asyncio.Queue[Any] = asyncio.Queue()

    def offer(self, event: dict[str, Any]) -> bool:
        """Queue one live event without waiting.

        Args:
            event: The event, as the bus stamped it.

        Returns:
            False when the subscription is closed, or was just dropped because
            its queue is full; the bus then forgets it.
        """
        if self._is_closed:
            return False
        if self._queue.qsize() >= self._max_queued:
            self.is_dropped = True
            self.close()
            return False
        self._queue.put_nowait(event)
        return True

    def close(self) -> None:
        """End the subscription; a waiting reader wakes and stops. Safe to call twice."""
        if self._is_closed:
            return
        self._is_closed = True
        self._on_close(self)
        self._queue.put_nowait(_END)

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        """The snapshot lines, then live events until closed or dropped."""
        return self._lines()

    async def _lines(self) -> AsyncIterator[dict[str, Any]]:
        """Yield the snapshot, then queued events; a drop skips whatever is still queued."""
        snapshot, self._snapshot = self._snapshot, []
        for line in snapshot:
            yield line
        while not self.is_dropped and (event := await self._queue.get()) is not _END:
            yield event
