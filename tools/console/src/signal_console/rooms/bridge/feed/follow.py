"""The event feed: new pages become `room.changed`, activity rows and `room.notice`.

Part of rooms/bridge. The cursor is saved after a page is published and written down, so a
crash can repeat a row and never loses one.
"""

import logging
from typing import Any

from signal_console.rooms import RoomsError, RoomsService, is_hex
from signal_console.rooms.bridge.calls import Calls
from signal_console.rooms.bridge.feed.cursor import CursorFile, is_cursor
from signal_console.rooms.bridge.feed.event import FeedEvent, activity_row, notice_of, read_event
from signal_console.rooms.bridge.feed.rows import RowLog
from signal_console.rooms.bridge.parts import Clocks, changed, send
from signal_console.rooms.log_once import LogOnce
from signal_console.rooms.shapes.fields import obj, rows

PAGE_SIZE = 200
MAX_PAGES = 5  # a tick
# A PC back from sleep mustn't raise last night's notifications.
NOTICE_MAX_AGE_S = 120.0
MAX_NOTICES = 20  # a tick: a listener's queue is short and one member can make many events
# The daemon's words for a cursor it won't take (tools/rooms, signal_rooms/events/feed.py).
# Only these start the feed over: any other refusal can pass, e.g. while the daemon starts.
BAD_CURSOR_WORDS = "that isn't an event cursor"
# The codes they can arrive under: the console's table says `refused`, a daemon `code` may not.
CURSOR_CODES = ("refused", "bad_request")
ASK_AGAIN_S = 60.0  # after /admin/view fails: a hung one costs a tick its whole time limit

log = logging.getLogger(__name__)


class Feed:
    """Follows /events/list from the saved cursor."""

    def __init__(
        self,
        service: RoomsService,
        calls: Calls,
        row_log: RowLog,
        cursor_file: CursorFile,
        clocks: Clocks,
    ) -> None:
        self._service, self._calls, self._rows = service, calls, row_log
        self._file, self._clocks = cursor_file, clocks
        self._ask_again_at = 0.0  # monotonic; when /admin/view may be asked after a failure
        self._cursor: str | None = None
        self._is_loaded = False
        self._own_key: str | None = None  # one identity for every room, so asked once
        self._file_trouble = LogOnce(log)
        self._page_trouble = LogOnce(log)

    async def poll(self) -> bool:
        """Handle what is new.

        Returns:
            Whether a kick was among it.

        Raises:
            RoomsError: The daemon can't be talked to.
        """
        if not await self._load():
            return False
        if self._cursor is None:
            await self._baseline()
            return False
        notices: list[dict[str, Any]] = []
        kicked = False
        try:
            for _ in range(MAX_PAGES):
                page = await self._page()
                if page is None:
                    break
                cursor = page["cursor"]
                if page.get("reset") is True:
                    changed(self._service, None, ["list"])
                    await self._save(cursor)
                    break
                kicked |= await self._handle(rows(page.get("events")), notices)
                is_moved = cursor != self._cursor
                await self._save(cursor)
                if page.get("more") is not True or not is_moved:
                    break
        finally:
            # A later page failing mustn't swallow the notices of pages already saved.
            for notice in notices[-MAX_NOTICES:]:
                send(self._service, "room.notice", notice)
        return kicked

    async def _load(self) -> bool:
        if self._is_loaded:
            return True
        try:
            self._cursor = await self._file.load()
        except OSError as error:
            # Starting over would skip rows, so wait until it can be read.
            self._file_trouble.warn(f"couldn't read the rooms cursor: {type(error).__name__}")
            return False
        self._is_loaded = True
        return True

    async def _save(self, cursor: str) -> None:
        if cursor == self._cursor:
            return
        self._cursor = cursor  # moves even when the write fails
        try:
            await self._file.save(cursor)
        except OSError as error:
            self._file_trouble.warn(f"couldn't save the rooms cursor: {type(error).__name__}")
        else:
            self._file_trouble.clear()

    async def _baseline(self) -> None:
        """Start from the newest event, publishing nothing."""
        reply = await self._calls.read("/events/list", {"limit": 1})
        if reply is not None and is_cursor(reply.get("cursor")):
            await self._save(reply["cursor"])

    async def _page(self) -> dict[str, Any] | None:
        """The next page; None when there is none to be had."""
        body = {"since": self._cursor, "limit": PAGE_SIZE}
        try:
            page = await self._calls.read("/events/list", body, raising=CURSOR_CODES)
        except RoomsError as error:
            if error.code not in CURSOR_CODES:
                raise
            if error.daemon_words != BAD_CURSOR_WORDS:
                self._page_trouble.warn(f"rooms bridge /events/list: {error.code}")
                return None  # keep the cursor and ask again next time
            self._cursor = None
            await self._baseline()
            return None
        self._page_trouble.clear()
        return page if page is not None and is_cursor(page.get("cursor")) else None

    async def _handle(self, raw: list[dict], notices: list[dict[str, Any]]) -> bool:
        """Publish one page's changes and write its rows; add its fresh events to `notices`."""
        events = [event for event in map(read_event, raw) if event is not None]
        await self._learn_own_key(events)
        parts: dict[str, set[str]] = {}
        lines: list[tuple[str, str]] = []
        fresh: list[dict[str, Any]] = []
        for event in events:
            parts.setdefault(event.room, set()).update(event.parts)
            if event.is_withdrawn:
                continue
            if row := activity_row(event):
                lines.append(row)
            if self._is_recent(event) and not self._is_own_share(event):
                fresh.append(notice_of(event))
        for room, room_parts in parts.items():
            changed(self._service, room, room_parts)
        self._rows.write(lines)
        notices.extend(fresh)
        return any(event.kind == "kick" for event in events)

    def _is_recent(self, event: FeedEvent) -> bool:
        """By when this PC saw it, never by the sender's `ts`."""
        return event.seen_at is not None and self._clocks.wall() - event.seen_at <= NOTICE_MAX_AGE_S

    def _is_own_share(self, event: FeedEvent) -> bool:
        """A file our own member shared: no news to us. False when we can't tell."""
        return event.kind == "file_shared" and event.who is not None and event.who == self._own_key

    async def _learn_own_key(self, events: list[FeedEvent]) -> None:
        """Ask who we are, at most once a page and only when a share needs it.

        A failed read never holds the page up: the notice then goes out, and nothing more
        is asked for ASK_AGAIN_S.

        Raises:
            RoomsError: `daemon_down`.
        """
        if self._own_key is not None or self._clocks.monotonic() < self._ask_again_at:
            return
        shares = [
            e
            for e in events
            if e.kind == "file_shared" and e.who and not e.is_withdrawn and self._is_recent(e)
        ]
        if not shares:
            return
        try:
            view = await self._calls.read("/admin/view", {"room": shares[0].room})
        except RoomsError as error:
            if error.code == "daemon_down":
                raise
            view = None
        key = obj(obj(view).get("you")).get("key")
        if is_hex(key, 64):
            self._own_key = key
        else:
            self._ask_again_at = self._clocks.monotonic() + ASK_AGAIN_S
