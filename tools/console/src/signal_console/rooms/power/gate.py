"""The desktop question in front of every write that signs, gives power or deletes for others.

The gate holds the raw client and sends the write itself: only after Allow, and only if the
body and question, built again from the daemon, are still the same.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from signal_console.rooms.daemon import RoomsClient
from signal_console.rooms.errors import RoomsError
from signal_console.rooms.ids import is_hex
from signal_console.rooms.power.client import copied, refused
from signal_console.rooms.power.locks import RoomLocks, read_under_lock, slow
from signal_console.rooms.power.paths import PATHS, Kind
from signal_console.rooms.power.question import Question

Confirm = Callable[[str, str], Awaitable[bool]]
# Builds the write's body and the question about it from the daemon's current state.
Ask = Callable[[], Awaitable[tuple[Mapping[str, Any], Question]]]

DIALOG_LIMIT_S = 120.0  # the dialog denies by itself after this long
# The second look at an /admin write reads a preview, which the daemon can take 11 s over
# (20 s is its limit). The lock is held meanwhile, so removing a grant in that room can wait.
ADMIN_READ_S = 25.0
# Failures of the second look that are told as they are; any other means the room changed.
_PASSED_ON = frozenset({"daemon_error", "not_built", "busy", "not_ready"})
BUSY_WORDS = "Another rooms action is still in progress. Finish it first."
CHANGED_WORDS = "The room changed while the dialog was open. Nothing changed. Look again and retry."
UNSURE_WORDS = "Couldn't tell whether it happened. Check before you try again."
DENIED_WORDS = "Not allowed on this PC's desktop. Nothing changed."
TIMED_OUT_WORDS = "Nobody answered in 2 minutes. Nothing changed."

log = logging.getLogger(__name__)


async def never_ask(title: str, message: str) -> bool:
    """The default `Confirm`: a missing wiring allows nothing."""
    log.error("rooms: no desktop dialog is wired, so nothing was allowed")
    return False


class Denied(Exception):
    """The dialog didn't end in Allow. Nothing was sent."""

    def __init__(self, title: str, timed_out: bool) -> None:
        super().__init__(title)
        self.title, self.timed_out = title, timed_out

    def body(self) -> dict[str, Any]:
        """The console's 200 reply for it."""
        words = TIMED_OUT_WORDS if self.timed_out else DENIED_WORDS
        return {"ok": False, "denied": True, "timedOut": self.timed_out, "words": words}


class NoAnswer(RoomsError):
    """The allowed write got no usable reply: it may or may not have happened."""

    def __init__(self, title: str, cause: RoomsError) -> None:
        super().__init__(cause.status, cause.code, UNSURE_WORDS)
        self.title = title


class Gate:
    """Asks on this PC's desktop, one rooms dialog at a time, then writes."""

    def __init__(
        self,
        raw: RoomsClient | None = None,
        locks: RoomLocks | None = None,
        confirm: Confirm = never_ask,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Without `raw` (the phone door's gate) nothing is ever asked or sent."""
        self._raw = raw
        self._locks = locks or RoomLocks()
        self.confirm = confirm
        self._clock = clock
        self._dialog = asyncio.Lock()

    async def ask_then_write(self, path: str, ask: Ask) -> dict[str, Any]:
        """Show the dialog `ask` builds and, after Allow, send its body to `path` once.

        Args:
            path: The daemon path; it must be of kind ASKS.
            ask: Returns `(body, question)` from the daemon's current state, with fresh reads
                every time (never a `RoomReads` used before). `body["room"]` is the room's id,
                and every value in the body that came from the daemon is read inside `ask`. It
                raises when the action isn't allowed, and takes no setting lock: the second
                time the gate holds it.

        Returns:
            The daemon's reply.

        Raises:
            Denied: Deny, closed or timed out.
            NoAnswer: The write was sent and its outcome is unknown.
            RoomsError: Anything else; nothing was sent, or the daemon refused it.
        """
        if self._raw is None or PATHS.get(path) is not Kind.ASKS:
            raise refused(path)
        if self._dialog.locked():
            raise RoomsError(409, "dialog_busy", BUSY_WORDS)
        async with self._dialog:  # no await since the check, so nobody queues
            body, shown = await _first_look(ask)
            if not is_hex(body.get("room"), 64):
                raise refused(path)
            lock = self._locks.of(body["room"], path)
            await self._confirm(shown)
            async with lock:
                await _second_look(path, ask, body, shown)
                try:
                    return await self._raw.write(path, body)
                except RoomsError as error:
                    if error.code in ("daemon_timeout", "daemon_error"):
                        raise NoAnswer(shown.title, error) from None
                    raise

    async def _confirm(self, shown: Question) -> None:
        """Raise unless the owner clicks Allow on `shown`."""
        message = shown.message()  # raises before a dialog opens when it can't be shown whole
        opened = self._clock()
        if await self.confirm(shown.title, message) is not True:
            raise Denied(shown.title, self._clock() - opened >= DIALOG_LIMIT_S)


async def _first_look(ask: Ask) -> tuple[dict[str, Any], Question]:
    """A private copy of the body, and the question to show for it.

    A read that got no reply is told as "nothing was changed".
    """
    try:
        body, shown = await ask()
    except RoomsError as error:
        if error.code == "daemon_timeout":
            raise slow() from None
        raise
    return copied(body), shown


async def _second_look(path: str, ask: Ask, body: dict[str, Any], shown: Question) -> None:
    """Raise unless the daemon still gives the body and question the owner said yes to."""
    limit_s = ADMIN_READ_S if path.startswith("/admin/") else None
    try:
        body_now, now = await read_under_lock(_first_look(ask), limit_s)
    except RoomsError as error:
        if error.is_down or error.code in _PASSED_ON:
            raise
        raise _changed() from None
    if body_now != body or not now.same_as(shown):
        raise _changed()


def _changed() -> RoomsError:
    return RoomsError(409, "changed_meanwhile", CHANGED_WORDS)
