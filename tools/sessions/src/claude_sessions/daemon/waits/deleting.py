"""Deleting the scheduler items of waits that are over, without anyone waiting for it.

Each delete is a `uv run` call that takes seconds, or fails. So an item is remembered (in
waits.json, through the registry) until it is gone: refresh tries again, after a minute and then
ever later up to once an hour, and at once after a daemon restart.
"""

import asyncio
import logging
import time
from collections.abc import Callable, Iterable

from claude_sessions.daemon.waits.link import SchedulerLink
from claude_sessions.daemon.waits.store import Wait

logger = logging.getLogger(__name__)

FIRST_RETRY_S = 60.0
MAX_RETRY_S = 60 * 60.0


class ItemDeleter:
    """The forgotten waits whose items may still be in the scheduler."""

    def __init__(
        self, link: SchedulerLink, waits: Iterable[Wait], on_change: Callable[[], None]
    ) -> None:
        """Args: link: the scheduler; waits: those left from before; on_change: saves `waits`."""
        self._link = link
        self._left = {wait.id: wait for wait in waits}
        self._on_change = on_change
        self._clock = time.monotonic
        # By wait id, those whose delete failed: the pause after it, and when it ends.
        self._pauses: dict[str, tuple[float, float]] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def waits(self) -> list[Wait]:
        """Those whose item isn't known to be gone."""
        return list(self._left.values())

    def keep(self, waits: Iterable[Wait]) -> None:
        """Remember these until their items are gone. The caller saves."""
        self._left.update((wait.id, wait) for wait in waits)

    def start(self, waits: list[Wait]) -> None:
        """Delete these waits' items in the background."""
        task = asyncio.create_task(self.run(waits), name="delete-wait-items")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def retry(self) -> None:
        """Try the remembered items whose pause is over again in the background, unless deletes
        are still running."""
        now = self._clock()
        due = [wait for wait in self.waits if self._pauses.get(wait.id, (0.0, now))[1] <= now]
        if due and not self._tasks:
            self.start(due)

    async def run(self, waits: list[Wait]) -> None:
        """Delete these waits' items; one that fails stays, for a later refresh.

        Two runs may meet on one item: the second finds it gone.
        """
        for wait in waits:
            try:
                await self._link.delete_item(wait.item_id, wait.agent_id)
            except Exception as error:  # Whatever it is, the others must still go.
                self._pause(wait, error)
                continue
            self._pauses.pop(wait.id, None)
            if self._left.pop(wait.id, None) is not None:
                self._on_change()

    def _pause(self, wait: Wait, error: Exception) -> None:
        """Wait twice as long as last time before the next try; only the first is logged."""
        if wait.id in self._pauses:
            pause = min(self._pauses[wait.id][0] * 2, MAX_RETRY_S)
        else:
            pause = FIRST_RETRY_S
            words = "Couldn't delete scheduler item %s, will keep trying: %r"
            logger.warning(words, wait.item_id, error)
        self._pauses[wait.id] = pause, self._clock() + pause

    async def close(self) -> None:
        """End the background deletes (daemon shutdown); the next start finishes them."""
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
