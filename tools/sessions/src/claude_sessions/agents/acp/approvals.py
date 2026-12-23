"""The agent's permission requests and the open owner cards, for one ACP session.

A request is put to the answerer only while a prompt of a turn nobody cancelled is out, for
the turn's own session and under a request id not seen before. Only an allow_once or a
reject_once option is ever picked. Cancelling (a reply, an interrupt, a close) withdraws
every card, and an answer that comes afterwards counts for nothing.
"""

import asyncio
import logging
from collections.abc import Callable, Coroutine, Mapping
from typing import Any

from claude_sessions.agents.acp.profile import Answerer
from claude_sessions.agents.acp.turn import Turn

logger = logging.getLogger(__name__)

ALLOW_ONCE, REJECT_ONCE = "allow_once", "reject_once"
CANCELLED = {"outcome": {"outcome": "cancelled"}}
# How long a cancelled card may take to be withdrawn before the turn goes on without it.
WITHDRAW_WAIT_S = 5.0


class OpenAsks:
    """The tasks waiting on the owner: approval cards and questions."""

    is_private = False  # Set for a private agent: an ask's error stays out of the log.

    def __init__(self) -> None:
        self._open: set[asyncio.Task] = set()

    def __len__(self) -> int:
        """How many wait."""
        return len(self._open)

    def start(self, asking: Coroutine[Any, Any, Any]) -> asyncio.Task:
        """Start asking."""
        task = asyncio.create_task(asking)
        self._open.add(task)
        return task

    async def answer(self, task: asyncio.Task) -> tuple[bool, Any]:
        """Wait for one ask.

        Returns:
            (True, its result), or (False, None) when it was cancelled meanwhile, however
            it then ended. An ask that raised answers (True, None).
        """
        await asyncio.wait({task})
        if task not in self._open or task.cancelled():
            return False, None
        self._open.discard(task)
        if task.exception() is not None:
            detail = None if self.is_private else task.exception()
            logger.warning("An ask failed; refusing", exc_info=detail)
            return True, None
        return True, task.result()

    def cancel(self) -> set[asyncio.Task]:
        """Withdraw everything that waits; returns the tasks still finishing."""
        cancelled, self._open = self._open, set()
        for task in cancelled:
            task.cancel()
        return cancelled

    async def withdraw(self) -> None:
        """cancel(), then wait until the cards are gone."""
        if cancelled := self.cancel():
            await asyncio.wait(cancelled, timeout=WITHDRAW_WAIT_S)


class Approvals:
    """Answers session/request_permission."""

    def __init__(self, asks: OpenAsks) -> None:
        self._asks = asks
        self._seen: set[int | str] = set()

    def request(
        self,
        request_id: int | str,
        params: Mapping,
        turn: Turn | None,
        answerer: Answerer,
    ) -> Coroutine[Any, Any, dict]:
        """Decide one request. The checks run now; the returned coroutine gives the reply.

        Args:
            request_id: The JSON-RPC id it came under.
            params: The request's params.
            turn: The turn whose prompt is out, or None when there is none.
            answerer: The gate.
        """
        is_repeat = request_id in self._seen
        self._seen.add(request_id)
        options = params.get("options")
        tool_call = params.get("toolCall")
        if turn is None or turn.is_stopping:
            return _replied(CANCELLED if turn else _picked(options, REJECT_ONCE))
        if params.get("sessionId") != turn.session_id or is_repeat:
            return _replied(_picked(options, REJECT_ONCE))
        if not isinstance(tool_call, Mapping):
            turn.note_refusal()
            return _replied(_picked(options, REJECT_ONCE))
        why = getattr(answerer, "why_refused", None)
        asking = self._asks.start(answerer.allows(tool_call))
        return self._decided(asking, options, turn, lambda: why(tool_call) if why else "")

    async def _decided(
        self, task: asyncio.Task, options: object, turn: Turn, why: Callable[[], str]
    ) -> dict:
        is_current, is_allowed = await self._asks.answer(task)
        if not is_current:
            return CANCELLED
        reply = _picked(options, ALLOW_ONCE if is_allowed is True else REJECT_ONCE)
        # Noted before the reply is written, so the prompt's reply can't overtake it.
        if is_allowed is not True or reply is CANCELLED:
            turn.note_refusal(why())
        return reply


def _picked(options: object, kind: str) -> dict:
    """The reply choosing the option of this kind, else cancelled.

    Option ids that repeat are cancelled too: one id would then mean two things.
    """
    listed = [o for o in options if isinstance(o, Mapping)] if isinstance(options, list) else []
    ids = [option.get("optionId") for option in listed]
    if not all(isinstance(i, str) for i in ids) or len(set(ids)) != len(ids):
        return CANCELLED
    for option in listed:
        if option.get("kind") == kind:
            return {"outcome": {"outcome": "selected", "optionId": option["optionId"]}}
    return CANCELLED


async def _replied(reply: dict) -> dict:
    return reply
