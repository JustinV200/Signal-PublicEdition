"""AskerQuestions: another member's room agent asks this PC's owner, who asked the ask.

Part of daemon/rooms/questions. The rooms tool polls `room_run_question`: the first poll shows the
question like any agent's (console card or desktop dialog), and a question nobody polls for
IDLE_S closes, so a stopped ask or a dead rooms daemon takes its dialog away. It has its own
dialog queue, so an open room question never holds up a manager's. The asker's session id is
no agent's, so nothing about it reaches main or any agent (daemon.main_relay).
"""

import asyncio
import logging
import time
import weakref
from collections import OrderedDict
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from signal_confirm import sanitize_text

from claude_sessions.agents import Question, QuestionOption
from claude_sessions.daemon.questions import (
    Answers,
    DialogAsker,
    QuestionRequest,
    QuestionRouter,
    RoomTag,
)

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

# No poll for this long closes the question.
IDLE_S = 30.0
CHECK_S = 1.0
MAX_DONE = 256
# The sizes a question item may hold (rooms' chat/agent/fields.py).
QUESTION_CHARS = 2000
HEADER_CHARS = 100
OPTION_CHARS = 120
ANSWER_CHARS = 500
NAME_CHARS = 80


def room_request_of(args: dict[str, Any]) -> QuestionRequest:
    """The request for one `room_run_question`'s (already checked) arguments.

    Every member text is cleaned to one line and cut. asker_id and asker_key are the
    caller's, from the item's signing key; no question text reaches them or the title.
    """
    asker_id = sanitize_text(args["asker_id"], NAME_CHARS)
    tag = RoomTag(
        args["room"],
        sanitize_text(args["room_name"], NAME_CHARS),
        args["ask"],
        asker_id,
        args["asker_key"],
    )
    questions = tuple(_question(entry) for entry in args["questions"])
    return QuestionRequest(
        f"room-{tag.room[:8]}", f"{asker_id}'s room agent", tag.room_name, questions, tag
    )


def _question(entry: dict[str, Any]) -> Question:
    labels = [sanitize_text(label, OPTION_CHARS) for label in entry["options"]]
    recommended = entry["recommended"]
    return Question(
        sanitize_text(entry["question"], QUESTION_CHARS),
        sanitize_text(entry["header"], HEADER_CHARS),
        tuple(QuestionOption(label, "") for label in labels),
        entry["multi"],
        None if recommended is None else labels[recommended],
    )


class AskerQuestions:
    """The room questions waiting for this PC's owner, by the question item's hash."""

    def __init__(
        self,
        router: QuestionRouter,
        dialog: DialogAsker | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """router is the owner's: its cards and presence are used, not its dialog queue."""
        self._router = QuestionRouter(router.pending, dialog or DialogAsker(), router.presence)
        self._clock = clock
        self._open: dict[str, asyncio.Task[None]] = {}
        self._seen: dict[str, float] = {}
        self._done: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def poll(self, key: str, request: QuestionRequest) -> dict[str, Any]:
        """Open the question, or look how it stands.

        Returns:
            {"state": "open"}, {"state": "answered", "answers": {"1": ...}} or
            {"state": "skipped"}.
        """
        if key in self._done:
            return dict(self._done[key])
        self._seen[key] = self._clock()
        if key not in self._open:
            self._open[key] = asyncio.create_task(self._wait(key, request))
        return {"state": "open"}

    async def _wait(self, key: str, request: QuestionRequest) -> None:
        """Ask until answered, skipped or nobody polls any more."""
        ask = asyncio.create_task(self._router.ask(request))
        try:
            while not ask.done() and self._clock() - self._seen[key] < IDLE_S:
                await asyncio.wait({ask}, timeout=CHECK_S)
            if ask.done():
                self._keep(key, request, ask.result())
        except Exception:  # the next poll opens it again
            logger.exception("Asking a room question failed")
        finally:
            ask.cancel()  # closes the card and any dialog
            await asyncio.gather(ask, return_exceptions=True)
            del self._open[key], self._seen[key]

    def _keep(self, key: str, request: QuestionRequest, answers: Answers) -> None:
        texts = [question.text for question in request.questions]
        numbered = {
            str(texts.index(text) + 1): cleaned
            for text, answer in (answers or {}).items()
            if (cleaned := sanitize_text(answer, ANSWER_CHARS))
        }
        self._done[key] = (
            {"state": "answered", "answers": numbered} if numbered else {"state": "skipped"}
        )
        while len(self._done) > MAX_DONE:
            self._done.popitem(last=False)


_CACHE: "weakref.WeakKeyDictionary[Any, AskerQuestions]" = weakref.WeakKeyDictionary()


def room_questions(manager: "SessionManager") -> AskerQuestions:
    """This manager's room questions (one each, made on first use)."""
    service = _CACHE.get(manager)
    if service is None:
        service = _CACHE[manager] = AskerQuestions(manager.questions)
    return service
