"""The console's client of the rooms daemon: reads retry once, writes never.

daemon.json is read on every call, so a restarted daemon (new port and token) is
followed. A route the daemon doesn't have is asked every time, so a stopped daemon is never
mistaken for one without it.
"""

import asyncio
import json
import logging
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import aiohttp

from signal_console.rooms.daemon.record import DaemonRecord, read_record
from signal_console.rooms.daemon.reply import BrokenReply, post_once
from signal_console.rooms.errors import (
    RoomsError,
    daemon_down,
    daemon_error,
    daemon_timeout,
)
from signal_console.rooms.log_once import LogOnce, in_room

# Reads in flight at once. Writes don't queue, so a slow read never delays a click.
MAX_READS = 8

log = logging.getLogger(__name__)


class _Dropped(Exception):
    """The connection closed without a reply (a stale token, or a daemon that stopped).

    Its one argument is the class name of the error that said so.
    """


class _Refused(Exception):
    """Nothing took the connection."""


class RoomsClient:
    """POSTs to the daemon with the console token."""

    def __init__(self, session: aiohttp.ClientSession, folder: Path) -> None:
        """`folder` is the daemon's state folder."""
        self._session = session
        self._folder = folder
        self._reads = asyncio.Semaphore(MAX_READS)
        # Per path and room, so one failing on every poll is logged once. Apart from `trouble`
        # below: sharing one would make the two messages replace each other every time.
        self._route_troubles: dict[tuple[str, str | None], LogOnce] = {}
        self._troubles: dict[tuple[str, str | None], LogOnce] = {}

    @property
    def folder(self) -> Path:
        """The daemon's state folder."""
        return self._folder

    def trouble(self, what: str, room: str | None) -> LogOnce:
        """The once-only log for failures of `what` in `room`, kept as long as the client."""
        return self._troubles.setdefault((what, room), LogOnce(log))

    async def read(
        self,
        path: str,
        body: Mapping[str, Any] | None = None,
        *,
        on_start: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        """Call a route that changes nothing; tried once more after a dropped connection.

        `on_start` is called once the call has its read slot.

        Raises:
            RoomsError: The daemon is down, slow, broken, or refused.
        """
        async with self._reads:
            if on_start:
                on_start()
            record = self._record()
            try:
                return await self._call(record, path, body)
            except _Dropped:
                pass
            except _Refused:
                # A refused connect takes about 2 s on Windows: only pay again for a new record.
                if read_record(self._folder) == record:
                    raise daemon_down() from None
            try:
                return await self._call(self._record(), path, body)
            except _Dropped as dropped:
                raise self._broken(path, (body or {}).get("room"), dropped.args[0]) from None
            except _Refused:
                raise daemon_down() from None

    async def write(self, path: str, body: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Call a route that changes something, exactly once.

        After a timeout or a dropped connection the change may still have happened.

        Raises:
            RoomsError: The daemon is down, slow, broken, or refused.
        """
        try:
            return await self._call(self._record(), path, body)
        except _Dropped as dropped:
            raise self._broken(path, (body or {}).get("room"), dropped.args[0]) from None
        except _Refused:
            raise daemon_down() from None

    def _record(self) -> DaemonRecord:
        """The current daemon.json."""
        record = read_record(self._folder)
        if record is None:
            raise daemon_down()
        return record

    async def _call(
        self, record: DaemonRecord, path: str, body: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        data = json.dumps(dict(body or {})).encode()
        room = (body or {}).get("room")
        # Each failure is raised after the `except` block, so no aiohttp error hangs off
        # ours: its repr holds the request headers, and so the token.
        try:
            reply = await post_once(self._session, record, path, data)
            self._route_trouble(path, room).clear()
            return reply
        # The order matters: aiohttp's timeout and connection errors share base classes.
        except (aiohttp.ConnectionTimeoutError, aiohttp.ClientConnectorError):
            failure = _Refused()
        except TimeoutError:
            failure = daemon_timeout()
        except (
            aiohttp.ServerDisconnectedError,
            aiohttp.ClientOSError,
            aiohttp.ClientPayloadError,
        ) as error:
            failure = _Dropped(type(error).__name__)
        except aiohttp.ClientError as error:
            failure = self._broken(path, room, type(error).__name__)
        except RoomsError as error:
            if isinstance(error, BrokenReply):
                self._warn(path, room, f"{error.code}, {error.seen}")
            else:
                self._route_trouble(path, room).clear()  # a refusal: the route answered properly
            raise
        raise failure

    def _broken(self, path: str, room: str | None, error_name: str) -> RoomsError:
        self._warn(path, room, error_name)
        return daemon_error()

    def _route_trouble(self, path: str, room: str | None) -> LogOnce:
        return self._route_troubles.setdefault((path, room), LogOnce(log))

    def _warn(self, path: str, room: str | None, trouble: str) -> None:
        """Log a failure when it changes, and again once it has worked in between."""
        self._route_trouble(path, room).warn(f"rooms daemon {path}{in_room(room)}: {trouble}")
