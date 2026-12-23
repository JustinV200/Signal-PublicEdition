"""RouteSlots: how many calls of one route may run at once.

Part of daemon/api. A handler runs on a thread that can't be stopped, even after its caller has
left. With a limit per route and a thread for every slot, a route that hangs fills only its own
slots: a chat send or a vote never waits for a thread.
"""

import asyncio
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from signal_rooms.daemon.service import ServiceError

ROUTE_LIMIT = 8  # the console makes at most 8 reads at once
SLOT_WAIT_S = 2.0  # lets a short burst through; under the console's 4 s limit
# These words are agreed with the console and must not change.
BUSY_TEXT = (
    "Too many earlier requests like this one are still running, so this one wasn't started. "
    "Try again in a moment."
)


class RouteSlots:
    """The slots of every route. Used from one event loop."""

    def __init__(self, paths: Iterable[str]) -> None:
        """One set of slots per route path."""
        self._slots = {path: asyncio.Semaphore(ROUTE_LIMIT) for path in paths}

    def make_pool(self) -> ThreadPoolExecutor:
        """A pool with a thread for every slot; threads start only when needed."""
        threads = max(1, ROUTE_LIMIT * len(self._slots))
        return ThreadPoolExecutor(threads, thread_name_prefix="route")

    async def run(self, path: str, work: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        """Run `work` on a worker thread once `path` has a free slot.

        Raises:
            KeyError: `path` isn't one of the paths given.
            ServiceError: no slot came free in time; `work` was not started.
        """
        slot = self._slots[path]
        try:
            await asyncio.wait_for(slot.acquire(), SLOT_WAIT_S)
        except TimeoutError:
            raise ServiceError(BUSY_TEXT) from None
        try:
            return await asyncio.to_thread(work)
        finally:
            # When the thread is done (the server never cancels a call before it closes).
            # Cancelling a call when its caller disconnects would break the limit.
            slot.release()
