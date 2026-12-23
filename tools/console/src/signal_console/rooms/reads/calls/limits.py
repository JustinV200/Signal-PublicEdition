"""The limits on extra reads, so a hung route costs its own field and nothing else.

Part of rooms/reads/calls. The room list makes one, and an open room's head and parts share one.

Accepted limit: when three slow rooms come first in the list, the other rooms' fields on the
timed-out paths read as unknown (never as good news) until the next poll. One hung route makes
the list take about 8 s, not one limit's 4: a second round of calls starts before the third
timeout counts. Only its own field is lost.
"""

import asyncio
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

from signal_console.rooms import RoomsError

EXTRA_LIMIT_S = 4.0  # one extra, counted from when it gets its read slot
EXTRAS_TOTAL_S = 10.0  # all of them together, as a backstop
PATH_IN_FLIGHT = 3  # calls to one path at once, so a hung route can't fill the read slots
PATH_TIMEOUTS = 3  # after this many on a path, the rest of its calls aren't made


class ExtraLimits:
    """One listing's, or one open room's, limits. Make it inside the running loop."""

    def __init__(self) -> None:
        self._by = asyncio.get_running_loop().time() + EXTRAS_TOTAL_S
        self._slots: defaultdict[str, asyncio.Semaphore] = defaultdict(
            lambda: asyncio.Semaphore(PATH_IN_FLIGHT)
        )
        self._timeouts: Counter[str] = Counter()

    async def run(self, path: str, read: Callable[[float], Awaitable[Any]]) -> Any:
        """`read(limit_s)`, or None without calling it once `path` has timed out too often.

        Raises:
            TimeoutError: A limit ran out.
            RoomsError: As `read`.
        """
        async with asyncio.timeout_at(self._by), self._slots[path]:
            if self._timeouts[path] >= PATH_TIMEOUTS:
                return None
            try:
                return await read(EXTRA_LIMIT_S)
            except TimeoutError:
                self._timeouts[path] += 1
                raise
            except RoomsError as error:
                if error.code == "daemon_timeout":
                    self._timeouts[path] += 1
                raise
