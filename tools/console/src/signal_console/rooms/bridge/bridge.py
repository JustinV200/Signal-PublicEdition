"""RoomsBridge: the one loop that asks the rooms daemon what happened and tells the pages.

Part of rooms/bridge. It keeps the times each thing is due and whether the daemon is up; the
feed, the overview and the watched rooms do the work. Ticks never overlap.
"""

import asyncio
import logging
import traceback
from collections.abc import Callable
from pathlib import Path

from signal_console.rooms import RoomsError, RoomsService
from signal_console.rooms.bridge.calls import Calls
from signal_console.rooms.bridge.feed import CursorFile, Feed, Record, RowLog
from signal_console.rooms.bridge.overview import Overview
from signal_console.rooms.bridge.parts import Clocks, changed
from signal_console.rooms.bridge.room_watch import RoomWatch

TICK_S = 1.0
FEED_S = 2.0  # with a page open
FEED_IDLE_S = 30.0  # without one: only activity rows and the cursor depend on it
OVERVIEW_S = 2.0
BACKOFF_S = (2.0, 4.0, 8.0, 30.0)

log = logging.getLogger(__name__)


SYSTEM_CLOCKS = Clocks()


class RoomsBridge:
    """Carries the daemon's events to the console's event stream and activity log."""

    def __init__(
        self,
        service: RoomsService,
        has_viewers: Callable[[], bool],
        record: Record,
        cursor_path: Path,
        clocks: Clocks = SYSTEM_CLOCKS,
    ) -> None:
        """Nothing is read until the first tick.

        Args:
            service: The console's rooms service (client, leases, publish).
            has_viewers: Whether any page's event stream is open.
            record: Adds Rooms activity rows, a list of (kind, text), in one write.
            cursor_path: Where the feed cursor is saved.
            clocks: Tests pass fakes.
        """
        self._service, self._has_viewers, self._clocks = service, has_viewers, clocks
        self._calls = Calls(service.client)
        rows = RowLog(record, clocks.monotonic)
        self._feed = Feed(service, self._calls, rows, CursorFile(cursor_path), clocks)
        self._overview = Overview(service, self._calls)
        self._watches: dict[str, RoomWatch] = {}
        self._ran: dict[str, float] = {}  # what -> when it last ran
        self._is_up: bool | None = None  # None until the daemon has been heard from
        self._failures = 0
        self._retry_at = 0.0

    async def run(self) -> None:
        """Tick about once a second until cancelled; an unexpected error is logged."""
        while True:
            started = self._clocks.monotonic()
            try:
                await self.tick()
            except Exception as error:
                _log_bug(error)
            await asyncio.sleep(max(0.0, TICK_S - (self._clocks.monotonic() - started)))

    async def tick(self) -> None:
        """One pass over whatever is due."""
        now = self._clocks.monotonic()
        if now < self._retry_at:
            return
        self._calls.answered = False
        try:
            await self._poll(now)
        except RoomsError as error:
            if not error.is_down:
                raise
            self._went_down(now)
        else:
            if self._calls.answered:
                self._came_back()

    async def _poll(self, now: float) -> None:
        has_viewers = self._has_viewers()
        feed_every_s = FEED_S if has_viewers else FEED_IDLE_S
        if self._is_due("feed", feed_every_s, now) and await self._feed.poll():
            # A kick changes unread counts with no event of its own: ask again now.
            self._ran.pop("overview", None)
        leased = self._service.leases.active()
        self._watches = {room: watch for room, watch in self._watches.items() if room in leased}
        if not has_viewers:
            return
        if self._is_due("overview", OVERVIEW_S, now):
            await self._overview.poll()
        await self._watch(leased, now)

    def _is_due(self, what: str, every_s: float, now: float) -> bool:
        """Whether `what` should run now; if so, it counts as run."""
        ran = self._ran.get(what)
        if ran is not None and now - ran < every_s:
            return False
        self._ran[what] = now
        return True

    async def _watch(self, leased: tuple[str, ...], now: float) -> None:
        """Poll every leased room at once.

        Raises:
            RoomsError: The daemon is down, once every room has finished.
        """
        for room in leased:
            if room not in self._watches:
                self._watches[room] = RoomWatch(self._service, self._calls, room)
        downs = await asyncio.gather(*(self._watch_room(room, now) for room in leased))
        for down in downs:
            if down is not None:
                raise down

    async def _watch_room(self, room: str, now: float) -> RoomsError | None:
        """One room in its own guard; the error that says the daemon is down, else None."""
        try:
            await self._watches[room].poll(now)
        except RoomsError as error:
            if error.code != "no_room":
                return error
            self._service.leases.end(room)
            del self._watches[room]
        except Exception as error:
            _log_bug(error)
        return None

    def _went_down(self, now: float) -> None:
        self._retry_at = now + BACKOFF_S[min(self._failures, len(BACKOFF_S) - 1)]
        self._failures += 1
        self._ran.clear()  # the retry asks everything at once
        if self._is_up is not False:
            log.info("the rooms daemon isn't answering; trying again with a backoff")
        if self._is_up:
            changed(self._service, None, ["list"])
        self._is_up = False

    def _came_back(self) -> None:
        if self._is_up is False:
            changed(self._service, None, ["list"])
        self._is_up = True
        self._failures = 0


def _log_bug(error: Exception) -> None:
    # Its class and where it happened, not its message: that can hold a member's text.
    frame = traceback.extract_tb(error.__traceback__)[-1]
    name, place = type(error).__name__, f"{Path(frame.filename).name}:{frame.lineno}"
    log.error("the rooms bridge failed: %s at %s", name, place)
