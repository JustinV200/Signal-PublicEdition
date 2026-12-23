"""One request's daemon reads, each (path, fields) asked once and shared by who needs it.

Part of rooms/reads/calls.
"""

import asyncio
import copy
import json
from collections import Counter
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any

from signal_console.rooms import (
    RoomIndex,
    RoomsClient,
    RoomsError,
    RoomsService,
    RoomsUi,
    room_index,
)
from signal_console.rooms.errors import daemon_error, daemon_timeout
from signal_console.rooms.log_once import in_room
from signal_console.rooms.reads.calls.answers import UNKNOWN, Answer
from signal_console.rooms.reads.calls.fits import misfit, sift
from signal_console.rooms.reads.calls.limits import ExtraLimits
from signal_console.rooms.reads.calls.whole import MEMBER_FED, WHOLE

# Routes that refuse a `room` in their body, so a per-room reader sends them none.
ROOMLESS = frozenset({"/sync/status", "/dm/list"})
UI_UNREADABLE_WORDS = "Couldn't read this PC's saved rooms settings."

# Starts the call; it is told to say when it has its read slot.
Call = Callable[[Callable[[], None]], Awaitable[Any]]


class RoomReads:
    """Reads for one request. Every reply is checked against `WHOLE`; one that isn't whole
    counts as a failed read, whoever asked.

    Attributes:
        client: The daemon client.
        room: Sent with every call; None for reads that aren't about one room.
        limits: What bounds each read; None for only the client's own timeouts.
    """

    def __init__(self, client: RoomsClient, room: str | None = None) -> None:
        self.client, self.room = client, room
        self.limits: ExtraLimits | None = None
        self._calls: dict[str, tuple[asyncio.Future[Any], asyncio.Event]] = {}
        self._waiting: Counter[str] = Counter()

    def limited(self, limits: ExtraLimits) -> "RoomReads":
        """The same shared calls, each waited for no longer than `limits` allow."""
        bounded = copy.copy(self)
        bounded.limits = limits
        return bounded

    async def get(self, path: str, **fields: Any) -> dict[str, Any]:
        """A required read: the reply, which is whole.

        Raises:
            RoomsError: The daemon is down, slow, broken, or refused.
            ValueError: A route in `MEMBER_FED`, whose reply may not be all: use `get_list`.
        """
        if path in MEMBER_FED:
            raise ValueError(f"{path} may not be all: use get_list")
        return (await self.get_list(path, **fields)).value

    async def get_list(self, path: str, **fields: Any) -> Answer:
        """A required read of a route in `MEMBER_FED`: not known when rows may be missing.

        Raises:
            RoomsError: As `get`.
        """
        return await self._bounded(path, partial(self._ask, path, fields))

    async def view(self) -> dict[str, Any]:
        """/admin/view for a part of the open room, never under `limits`: the head needs it
        too and fails the whole reply without it, so a part waits for it as long as the head.

        Raises:
            RoomsError: As `get`.
        """
        return (await self._ask("/admin/view", {}, None)).value

    async def maybe(self, path: str, *, if_missing: Answer = UNKNOWN, **fields: Any) -> Answer:
        """An extra read: not known when it fails, is too slow or isn't whole.

        Args:
            path: The daemon path.
            if_missing: The answer when the daemon has no such route. Leave it out unless the
                route came with its feature, so that no route means there is nothing to tell.
            fields: The body, beside the room.

        Raises:
            RoomsError: Only `daemon_down`.
        """
        return await self._extra(path, partial(self.get_list, path, **fields), if_missing)

    async def maybe_index(self) -> Answer:
        """The list of rooms (RoomIndex) as an extra. With a row left out it still has its
        value, but isn't known.

        Raises:
            RoomsError: Only `daemon_down`.
        """

        path = "/rooms/list"

        async def call(started: Callable[[], None]) -> Answer:
            index: RoomIndex = await room_index(self.client, started)
            return Answer(index, index.is_whole)

        read = partial(self._bounded, path, partial(self._shared, "index", call))
        return await self._extra(path, read, UNKNOWN)

    async def _bounded(self, path: str, read: Callable[[float | None], Awaitable[Any]]) -> Any:
        """`read(limit_s)` under our limits; a limit that ran out is a `daemon_timeout`."""
        if self.limits is None:
            return await read(None)
        try:
            reply = await self.limits.run(path, read)
        except TimeoutError:
            reply = None
        if reply is None:  # too slow, or not asked because the path was too slow before
            raise daemon_timeout()
        return reply

    async def _extra(
        self,
        what: str,
        read: Callable[[], Awaitable[Answer]],
        if_missing: Answer,
    ) -> Answer:
        trouble = self.client.trouble(what, self.room)  # outlives the request: one line, not
        try:  # one per poll
            answer = await read()
        except RoomsError as error:
            if error.code == "daemon_down":
                raise
            if error.code == "not_built":
                return if_missing
            # A refusal is ordinary; a broken or slow daemon isn't.
            if error.code in ("daemon_error", "daemon_timeout"):
                trouble.warn(f"rooms extra read {what}{in_room(self.room)} failed: {error.code}")
            return Answer(None, is_known=False, error=error)
        trouble.clear()
        return answer

    async def _ask(self, path: str, fields: dict[str, Any], limit_s: float | None) -> Answer:
        body = fields
        if self.room is not None and path not in ROOMLESS:
            body = {"room": self.room, **fields}
        pattern, fed = WHOLE[path], MEMBER_FED.get(path, ())  # a new route needs its row there

        async def call(started: Callable[[], None]) -> Answer:
            reply = await self.client.read(path, body, on_start=started)
            trouble = self.client.trouble(f"{path} reply", self.room)
            reply, is_all = sift(reply, pattern, fed, fields.get("limit"))
            if place := misfit(reply, {**pattern, **dict.fromkeys(fed, list)}):
                trouble.warn(f"rooms daemon {path}{in_room(self.room)}: odd reply at {place}")
                raise daemon_error()
            trouble.clear()
            return Answer(reply, is_all)

        return await self._shared(f"{path} {json.dumps(fields, sort_keys=True)}", call, limit_s)

    async def _shared(self, key: str, call: Call, limit_s: float | None) -> Any:
        if key not in self._calls:
            started = asyncio.Event()
            task = asyncio.ensure_future(call(started.set))
            task.add_done_callback(_retrieve)
            self._calls[key] = (task, started)
        task, started = self._calls[key]
        self._waiting[key] += 1
        try:
            if limit_s is not None:
                await _until_started(task, started)
            async with asyncio.timeout(limit_s):
                # Shielded: one caller giving up mustn't cancel what the others wait for.
                return await asyncio.shield(task)
        finally:
            self._waiting[key] -= 1
            if not self._waiting[key] and not task.done():
                task.cancel()  # nobody wants it any more: free its read slot
                del self._calls[key]


async def _until_started(task: asyncio.Future[Any], started: asyncio.Event) -> None:
    """Wait until the call has its read slot (or has ended); never cancels it."""
    waiter = asyncio.ensure_future(started.wait())
    try:
        await asyncio.wait({task, waiter}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        waiter.cancel()


def _retrieve(task: asyncio.Future[Any]) -> None:
    """Mark a failure as seen, so a cancelled request leaves no "never retrieved" warning."""
    if not task.cancelled():
        task.exception()


async def saved_ui(service: RoomsService) -> RoomsUi:
    """The page's saved values, for replies that show them.

    Raises:
        RoomsError: The file is there and can't be read, so nothing in it may show as unset.
    """
    try:
        return await service.ui.read()
    except OSError:  # RoomsUiState logs it
        raise RoomsError(502, "daemon_error", UI_UNREADABLE_WORDS) from None
