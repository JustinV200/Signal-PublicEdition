"""The only daemon client the rooms routes get: it calls what the path table allows.

A path of kind ASKS is refused by `write` apart from its quiet bodies. `write_if_no_dialog`
sends one the daemon's preview says needs no dialog; `Gate` sends the rest with its own raw
client, after the owner said Allow.
"""

import json
import logging
from collections.abc import Callable, Collection, Mapping
from pathlib import Path
from typing import Any

from signal_console.rooms.daemon import RoomsClient
from signal_console.rooms.errors import RoomsError
from signal_console.rooms.log_once import LogOnce
from signal_console.rooms.power.locks import read_under_lock, slow
from signal_console.rooms.power.paths import (
    ALSO_READ,
    PATHS,
    PHONE_PATHS,
    Kind,
    is_quiet,
    preview_of,
)

REFUSED_WORDS = "That can't be done from here."
_ACCESS, _ACCESS_SET = "/agent/access", "/agent/access/set"
_PREVIEW = "/admin/preview"

log = logging.getLogger(__name__)


def refused(path: str) -> RoomsError:
    """Log that `path` was stopped here (never its body) and build the 409 to raise."""
    log.error("rooms daemon %s: not allowed from here, nothing sent", path)
    return RoomsError(409, "refused", REFUSED_WORDS)


def _nothing_sent(error: RoomsError) -> RoomsError:
    """A failed read before a write: never a code that reads as "it may have happened"."""
    return slow() if error.code in ("daemon_timeout", "daemon_error") else error


def copied(body: Mapping[str, Any] | None) -> dict[str, Any]:
    """A private JSON copy, so what is checked is what is sent, whatever the caller does next."""
    return json.loads(json.dumps(dict(body or {})))


class GuardedClient:
    """A `RoomsClient` cut to a path table; stands in for one by shape."""

    def __init__(self, raw: RoomsClient, paths: Mapping[str, Kind] = PATHS) -> None:
        """`paths` is the table this client may use; a path outside it is refused."""
        self._raw, self._paths = raw, paths

    @property
    def folder(self) -> Path:
        """The daemon's state folder."""
        return self._raw.folder

    def trouble(self, what: str, room: str | None) -> LogOnce:
        """As `RoomsClient.trouble`."""
        return self._raw.trouble(what, room)

    def for_phone(self) -> "GuardedClient":
        """The same daemon, cut to what the phone door may send."""
        return GuardedClient(
            self._raw, {path: kind for path, kind in self._paths.items() if path in PHONE_PATHS}
        )

    def may(self, path: str) -> bool:
        """Whether `path` is in this client's table, so a read can skip what it would refuse."""
        return path in self._paths

    async def read(
        self,
        path: str,
        body: Mapping[str, Any] | None = None,
        *,
        on_start: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        """As `RoomsClient.read`, for a path that only reads.

        Raises:
            RoomsError: The path or body isn't a read, or the daemon failed.
        """
        sent = copied(body)
        kind = self._paths.get(path)
        only_reads = path in ALSO_READ and sent.keys() <= {"room"}
        if kind is None or not (kind is Kind.READ or only_reads):
            raise refused(path)
        return await self._raw.read(path, sent, on_start=on_start)

    async def write(self, path: str, body: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """As `RoomsClient.write`, for a change that needs no dialog.

        Raises:
            RoomsError: The path or body isn't one of those, or the daemon failed.
        """
        sent = copied(body)
        kind = self._paths.get(path)
        is_allowed = kind in (Kind.CONTENT, Kind.WRITE) or (
            kind is Kind.ASKS and is_quiet(path, sent)
        )
        if not is_allowed:
            raise refused(path)
        return await self._raw.write(path, sent)

    async def write_if_no_dialog(self, path: str, body: Mapping[str, Any]) -> dict[str, Any] | None:
        """Send an admin write only if the daemon's preview of it says no dialog is needed.

        For `/admin/reinstate`, `setting`, `grant` and `powers`. A body that only takes
        something away goes through `write`, which reads nothing. Never wrap this in
        `read_under_lock`: that could cut it off after the write was sent and say nothing changed.

        Returns:
            The daemon's reply, or None when nothing was sent and the write needs
            `Gate.ask_then_write` (the preview didn't say both `allowed: true` and
            `needs_dialog: false`).

        Raises:
            RoomsError: This client may not, the preview failed (nothing sent), or the write did.
        """
        sent = copied(body)
        asked = preview_of(path, sent)
        if asked is None or path not in self._paths or _PREVIEW not in self._paths:
            raise refused(path)
        try:
            preview = await self.read(_PREVIEW, asked)
        except RoomsError as error:
            raise _nothing_sent(error) from None
        if preview.get("allowed") is not True or preview.get("needs_dialog") is not False:
            return None
        return await self._raw.write(path, sent)

    async def remove_picks(self, room: str, picks: Collection[str]) -> dict[str, Any] | None:
        """Take `picks` out of the room's saved tool picks; it can't add one.

        The one way to write a set that still holds a risky pick without a dialog. The caller
        holds the lock of `/agent/access/set` (`RoomLocks.of`).

        Returns:
            The daemon's reply, or None when nothing in `picks` was saved.

        Raises:
            RoomsError: This client may not, the saved picks can't be read, or the daemon failed.
        """
        if _ACCESS not in self._paths or _ACCESS_SET not in self._paths:
            raise refused(_ACCESS_SET)
        try:
            access = await read_under_lock(self.read(_ACCESS, {"room": room}))
        except RoomsError as error:
            raise _nothing_sent(error) from None
        saved, rev = access.get("tool_picks"), access.get("rev")
        if not isinstance(saved, list) or not all(isinstance(pick, str) for pick in saved):
            raise slow()
        kept = [pick for pick in saved if pick not in picks]
        if len(kept) == len(saved):
            return None
        body: dict[str, Any] = {"room": room, "tool_picks": kept}
        # A set that still holds a pick isn't "all off" to the daemon, which then wants the
        # `rev` it was decided on; if the picks changed since, it writes nothing. An empty set
        # goes without one, so turning everything off is never refused.
        if kept and type(rev) is int:
            body["was"] = rev
        return await self._raw.write(_ACCESS_SET, body)
