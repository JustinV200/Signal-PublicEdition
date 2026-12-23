"""OwnerStarts: the requests behind owner_start, one confirm window at a time.

The owner's Allow in that window is the one way to a new unmarked manager while
main is marked. The caller names each request, so a lost reply never starts two:
the record carries the id (on disk before anything runs), and this remembers in
memory what happened to the ones that have no record.
"""

import asyncio
import hashlib
import json
import logging
import math
import time
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any

from claude_sessions.approvals import PermissionModeError
from claude_sessions.daemon.owner_start.text import TITLE
from claude_sessions.daemon.owner_start.window import Answer, ask_owner
from claude_sessions.daemon.session import SessionError, SessionRecord
from claude_sessions.repos.worktrees import WorktreeError

logger = logging.getLogger(__name__)

PAUSE_S = 60.0  # After a window that ended without an Allow.
MAX_KEPT = 50  # Requests remembered in memory, oldest finished ones dropped first.

_ENDINGS = {
    Answer.DENIED: "You clicked Deny or closed the window.",
    Answer.NO_ANSWER: "Nobody answered the window within 5 minutes.",
    Answer.NO_WINDOW: "The confirm window couldn't open on this PC.",
}
_REUSED_ID = "This request id was already used for a different start. Use a new one."
_BUSY = (
    "A confirm window is already open on the PC, or its manager is still starting. Finish "
    "that one first."
)
_UNKNOWN = (
    "Signal has no record of this request, and no agent in its list came from it. Start "
    "again if you still want it."
)
_WRONG = "Something went wrong; see the daemon's log."


@dataclass(frozen=True)
class OwnerAsk:
    """One start as asked for.

    Attributes:
        id: The caller's request id (32 hex).
        digest: ask_digest() of what was asked; kept in memory only.
    """

    id: str
    digest: str


@dataclass
class _Request:
    digest: str
    state: str = "asking"  # asking, started, denied or failed
    agent: str | None = None
    error: str | None = None
    reason: str | None = None


def ask_digest(repo: str, prompt: str, name: str | None, model: str | None, kind: str) -> str:
    """What makes two asks the same: the repo as sent, the normalised prompt and the options."""
    asked = json.dumps([repo, prompt, name, model, kind])
    return hashlib.sha256(asked.encode("ascii")).hexdigest()


def reply(ask_id: str, state: str, **fields: str | None) -> dict[str, Any]:
    """The shape both owner ops return."""
    empty = {"agent": None, "error": None, "reason": None}
    return {"request": ask_id, "state": state, **empty, **fields}


def unknown_reply(ask_id: str) -> dict[str, Any]:
    """The answer for a request nothing is known about and nothing came from."""
    return reply(ask_id, "unknown", error=_UNKNOWN)


class OwnerStarts:
    """The requests, the open window and the pause after one that ended without an Allow."""

    def __init__(
        self,
        show: Callable[[str, str], Awaitable[Answer]] = ask_owner,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Args: show: the window, (title, message) -> Answer; clock: seconds, for the pause."""
        self._show = show
        self._clock = clock
        self._requests: dict[str, _Request] = {}
        self._task: asyncio.Task[None] | None = None
        self._is_creating = False
        self._paused_until = 0.0

    def find(self, ask_id: str, records: Iterable[SessionRecord]) -> dict[str, Any] | None:
        """The request as it is now, or None when nothing is known and no record came from it."""
        record = next((r for r in records if r.owner_request == ask_id), None)
        if record is not None:
            return reply(ask_id, "started", agent=record.id)
        request = self._requests.get(ask_id)
        if request is None:
            return None
        if request.state == "started":  # Its agent was removed since.
            del self._requests[ask_id]
            return None
        return reply(ask_id, request.state, error=request.error, reason=request.reason)

    def repeat(self, ask: OwnerAsk, records: Iterable[SessionRecord]) -> dict[str, Any] | None:
        """find(), for an ask sent again.

        Raises:
            SessionError: The id is remembered for a different start.
        """
        found = self.find(ask.id, records)
        request = self._requests.get(ask.id)
        if request is not None and request.digest != ask.digest:
            raise SessionError(_REUSED_ID)
        return found

    def refuse_if_busy(self) -> None:
        """Refuse a new window while one is open or starting, and during the pause.

        Raises:
            SessionError: See above.
        """
        if self._task is not None and not self._task.done():
            raise SessionError(_BUSY)
        wait_s = self._paused_until - self._clock()
        if wait_s > 0:
            raise SessionError(
                "The last confirm window ended without an Allow. Try again in "
                f"{math.ceil(wait_s)} seconds."
            )

    def begin(
        self, ask: OwnerAsk, text: str, create: Callable[[], Awaitable[dict[str, Any]]]
    ) -> dict[str, Any]:
        """Remember the request and open the window in the background.

        Args:
            ask: The new request; call refuse_if_busy() first, with no await between.
            text: The window's message.
            create: Makes the manager after an Allow; returns its status.

        Returns:
            The request, state "asking".
        """
        request = _Request(ask.digest)
        self._requests[ask.id] = request
        self._forget_old()
        self._is_creating = False
        self._task = asyncio.get_running_loop().create_task(self._run(request, text, create))
        return reply(ask.id, "asking")

    async def close(self) -> None:
        """Close an open window (daemon shutdown); a manager being created is waited for."""
        if self._task is None:
            return
        if not self._is_creating:
            self._task.cancel()
        await asyncio.wait({self._task})

    async def _run(
        self, request: _Request, text: str, create: Callable[[], Awaitable[dict[str, Any]]]
    ) -> None:
        try:
            answer = await self._show(TITLE, text)
        except Exception:
            logger.exception("The confirm window failed")
            answer = Answer.NO_WINDOW
        if answer is not Answer.ALLOW:
            request.state, request.reason = "denied", answer.value
            request.error = _ENDINGS[answer]
            self._paused_until = self._clock() + PAUSE_S
            return
        self._is_creating = True
        try:
            status = await create()
        except (SessionError, WorktreeError, PermissionModeError) as error:
            request.state, request.error = "failed", str(error)
        except Exception:
            logger.exception("Creating an allowed manager failed")
            request.state, request.error = "failed", _WRONG
        else:
            request.state, request.agent = "started", status["id"]

    def _forget_old(self) -> None:
        excess = len(self._requests) - MAX_KEPT
        finished = [key for key, r in self._requests.items() if r.state != "asking"]
        for key in finished[: max(excess, 0)]:
            del self._requests[key]
