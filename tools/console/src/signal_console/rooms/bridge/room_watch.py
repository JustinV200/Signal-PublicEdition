"""One leased room: its threads, who is there, who is typing or reading, and working asks.

Part of rooms/bridge. It remembers what it last published, and is dropped with the lease.
"""

from typing import Any

from signal_console.rooms import RoomsError, RoomsService
from signal_console.rooms.bridge.calls import Calls
from signal_console.rooms.bridge.chat_diff import compare, messages_of
from signal_console.rooms.bridge.parts import changed, send
from signal_console.rooms.shapes import (
    Named,
    names_of,
    presence_rows,
    room_message,
    seen_rows,
    typing_people,
    working_asks,
)
from signal_console.rooms.shapes.fields import obj, rows

THREADS = ("chat", "agent")
PAGE_SIZE = 50
# What the `agent` part draws from /agent/status besides `asks`. Only these, so a field nobody
# shows can't have the part read again and again.
AGENT_FIELDS = ("enabled", "payer", "thread_pct", "last_compact", "last_clear", "last_error")
STATUS_EVERY_S = 2.0
REST_S = 10.0  # after a timeout, so one slow room doesn't slow every tick


class RoomWatch:
    """The saved state of one room."""

    def __init__(self, service: RoomsService, calls: Calls, room: str) -> None:
        self._service, self._calls, self._room = service, calls, room
        self._names: dict[str, Named] = {}
        self._own_key = ""
        self._known: dict[str, list[str]] = {}  # thread -> the last page's hashes
        self._said: dict[str, Any] = {}  # what was last published, by name
        self._odd: dict[str, set[str]] = {}  # thread -> its messages without a usable hash
        self._status_at: float | None = None
        self._rest_until = 0.0

    async def poll(self, now: float) -> None:
        """Publish what changed in the room.

        Raises:
            RoomsError: `daemon_down` or `no_room`.
        """
        if now < self._rest_until:
            return
        try:
            await self._presence()  # first, so the messages have names
            await self._threads()
            if self._status_at is None or now - self._status_at >= STATUS_EVERY_S:
                self._status_at = now
                await self._working()
        except RoomsError as error:
            if error.code != "daemon_timeout":
                raise
            self._rest_until = now + REST_S

    def _is_new(self, name: str, value: list) -> bool:
        """Whether `value` differs from what was said; a first, empty one doesn't.

        Not for `working`, whose first answer is always said.
        """
        if self._said.get(name, []) == value:
            return False
        self._said[name] = value
        return True

    def _say(self, name: str, **data: Any) -> None:
        send(self._service, name, {"room": self._room, **data})

    async def _read(self, path: str, **fields: Any) -> dict[str, Any] | None:
        return await self._calls.read(path, {"room": self._room, **fields})

    async def _presence(self) -> None:
        reply = await self._read("/presence/view")
        if reply is None:
            return
        self._names = names_of({"members": reply.get("members")})
        you = [row for row in rows(reply.get("members")) if row.get("you") is True]
        self._own_key = str(you[0].get("key")) if you else ""
        members = presence_rows(reply.get("members"))
        # last_seen moves on every heartbeat of someone online: compare it only when offline.
        key = [(m["key"], m["online"], None if m["online"] else m["lastSeen"]) for m in members]
        if self._is_new("presence", key):
            self._say("room.presence", members=members)
        people = typing_people(reply.get("typing"), self._names)
        if self._is_new("typing", people):
            self._say("room.typing", people=people)
        seen = obj(reply.get("seen"))
        for thread in THREADS:
            readers = seen_rows(seen.get(thread), self._names)
            if self._is_new(f"seen {thread}", readers):
                self._say("room.receipt", thread=thread, seen=readers)

    async def _threads(self) -> None:
        must_reread = False
        try:
            for thread in THREADS:
                must_reread |= await self._thread(thread)
        finally:
            # Also when the second thread fails: the first one's state has already moved on.
            if must_reread:
                changed(self._service, self._room, ["thread"])

    async def _thread(self, thread: str) -> bool:
        """Publish the thread's new lines; True when the page must read the thread again."""
        page = await self._read("/chat/list", thread=thread, limit=PAGE_SIZE)
        if page is None or not isinstance(page.get("messages"), list):
            return False
        known = self._known.get(thread)
        messages = messages_of(page)
        self._known[thread] = [row["hash"] for row in messages]
        # No hash to follow these by: by their text, so each has the page read once.
        odd = {repr(row) for row in page["messages"] if row not in messages}
        is_new_odd = not odd <= self._odd.get(thread, set())
        self._odd[thread] = odd
        if known is None:
            # A line that came between the page's own read and this one would never show.
            return True
        change = compare(known, page)
        is_shown = True
        for raw in change.new:
            if message := room_message(raw, self._names):
                self._say(f"room.{thread}", message=message)
            else:
                is_shown = False  # the page's own read counts it as skipped
        return change.reload or is_new_odd or not is_shown

    async def _working(self) -> None:
        reply = await self._read("/agent/status")
        if reply is None:
            return
        raw = reply.get("asks")
        asks: list | None = working_asks(raw, self._names, self._own_key)
        if not isinstance(raw, list) or len(asks) != len(raw):
            asks = None  # who is working can't be said: the page reads `agent`, which says so
        # A first answer counts as a change in both: the page's `agent` part may be older than
        # this lease, holding who paid then, or an ask that has ended since.
        status = {name: reply.get(name) for name in AGENT_FIELDS}
        is_stale = self._said.get("agent") != status
        self._said["agent"] = status
        is_news = "working" not in self._said or self._said["working"] != asks
        if is_news:
            was_unreadable = "working" in self._said and self._said["working"] is None
            is_stale = is_stale or asks is None or was_unreadable
            self._said["working"] = asks
        if is_stale:
            changed(self._service, self._room, ["agent"])
        if is_news and asks is not None:
            self._say("room.working", asks=asks)
