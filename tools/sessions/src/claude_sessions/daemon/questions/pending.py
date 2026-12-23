"""PendingQuestions: an agent's question waits as a `question` event until answered or skipped.

open() publishes the question (spec 7.5a, plan D8): the console shows it as a
dialog on the desktop and phone, the question relay tells main, and the
router may show the desktop dialog too. Whoever answers first wins: the
console or main through the `answer_question` op, or the desktop dialog.
A skip, and no answer within the timeout (15 minutes by default), both tell
the agent it was skipped. Answers name each question by its exact text or its
1-based number (main's relay note shows only the number reliably). When the
wait ends a `question_resolved` event says how, so every dialog can close.
"""

import asyncio
import logging
import uuid
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from typing import Any

from claude_sessions.agents import Question
from claude_sessions.config import DEFAULT_QUESTION_TIMEOUT_S

logger = logging.getLogger(__name__)

QUESTION_ID_PREFIX = "q-"
QUESTION_ID_HEX_CHARS = 8
# How a wait ended, in question_resolved events.
ANSWERED = "answered"
SKIPPED = "skipped"
TIMED_OUT = "timed_out"
CANCELLED = "cancelled"

# The first line of a room question, everywhere it shows.
ROOM_NOTE = "Answer only, not an approval. Everyone in the room sees your answer."

# EventBus.publish(agent_id, turn_id, kind, payload); passed in, like the ConsoleApprover's.
Publish = Callable[[str, str | None, str, dict[str, Any]], object]
# Each answered question's answer keyed by its text; None for skipped.
Answers = dict[str, str] | None


class QuestionError(ValueError):
    """An answer that doesn't fit the question it answers (the reason says why)."""


@dataclass(frozen=True)
class RoomTag:
    """Where a room agent's question to this PC's owner comes from (see QuestionRequest.room).

    Attributes:
        room: The room id.
        room_name: Its name, cleaned to one line.
        ask: The ask the asking run answers.
        asker_id: The short id of the member whose agent asks, from the signing key.
        asker_key: That member's identity key.
    """

    room: str
    room_name: str
    ask: str
    asker_id: str
    asker_key: str


@dataclass(frozen=True)
class QuestionRequest:
    """One ask from an agent: the questions of one ask-tool call.

    Attributes:
        session_id: The asking agent (main or a manager).
        asker_name: Its name, as the tree shows it.
        repo_name: The repo it runs in.
        questions: The questions, in order.
        room: Set for a question from another member's room agent.
    """

    session_id: str
    asker_name: str
    repo_name: str
    questions: tuple[Question, ...]
    room: RoomTag | None = None


@dataclass
class _Waiting:
    """A published question and the future its answer lands in."""

    request: QuestionRequest
    answer: asyncio.Future[Answers]


class PendingQuestions:
    """Questions waiting by id, each answered, skipped or timed out."""

    def __init__(
        self,
        publish: Publish,
        timeout_s: float = DEFAULT_QUESTION_TIMEOUT_S,
        event_type: str = "question",
    ) -> None:
        """Configure the waits.

        Args:
            publish: The event bus's publish.
            timeout_s: Seconds a question waits before it counts as skipped.
            event_type: The event a question is published as; the end is "<it>_resolved".
        """
        self._publish = publish
        self._timeout_s = timeout_s
        self._event_type = event_type
        self._waiting: dict[str, _Waiting] = {}

    @property
    def timeout_s(self) -> float:
        """Seconds a question waits before it counts as skipped (the dialog gets the same)."""
        return self._timeout_s

    def open(self, request: QuestionRequest, route: str) -> str:
        """Publish the request as a question event and start waiting for its answer.

        Args:
            request: The ask.
            route: Where the owner is asked ("console" or "dialog"), shown in the event.

        Returns:
            The question id; pass it to wait().
        """
        question_id = f"{QUESTION_ID_PREFIX}{uuid.uuid4().hex[:QUESTION_ID_HEX_CHARS]}"
        future = asyncio.get_running_loop().create_future()
        self._waiting[question_id] = _Waiting(request, future)
        fields = _event_fields(question_id, request, route)
        self._publish(request.session_id, None, self._event_type, fields)
        return question_id

    async def wait(self, question_id: str) -> Answers:
        """Wait for the answer to an open question, then publish how it ended.

        Args:
            question_id: From open().

        Returns:
            The answers, or None when skipped, timed out or cancelled.
        """
        waiting = self._waiting[question_id]
        answers, outcome = None, CANCELLED
        try:
            async with asyncio.timeout(self._timeout_s):
                answers = await waiting.answer
            outcome = ANSWERED if answers else SKIPPED
        except TimeoutError:
            outcome = TIMED_OUT
            logger.warning("Question %s wasn't answered in time; skipping it", question_id)
        finally:
            del self._waiting[question_id]
            resolved = {"id": question_id, "outcome": outcome}
            ended = f"{self._event_type}_resolved"
            self._publish(waiting.request.session_id, None, ended, resolved)
        return answers

    def agent_of(self, question_id: str) -> str | None:
        """The agent whose question is waiting under this id, or None."""
        waiting = self._waiting.get(question_id)
        return None if waiting is None else waiting.request.session_id

    def answer(self, question_id: str, answers: Mapping[str, str] | None) -> bool:
        """Answer or skip a waiting question.

        Args:
            question_id: The id from its question event.
            answers: Answers keyed by question text or 1-based question number
                (some questions may be left out), or None to skip.

        Returns:
            True if the question was waiting; False if the id is unknown or it
            already ended (a stale dialog).

        Raises:
            QuestionError: answers is empty, names a question this one doesn't
                ask (neither its text nor its number), answers one question twice
                (by its text and its number), or holds a blank answer.
        """
        waiting = self._waiting.get(question_id)
        if waiting is None or waiting.answer.done():
            return False
        keyed = None if answers is None else _keyed_by_text(waiting.request, answers)
        waiting.answer.set_result(keyed)
        return True


def _keyed_by_text(request: QuestionRequest, answers: Mapping[str, str]) -> dict[str, str]:
    """The answers keyed by question text, refusing any that don't fit the request.

    A key is a question's exact text (the console) or its 1-based number as a
    string (main, whose relay note shows the text escaped and shortened).

    Raises:
        QuestionError: See PendingQuestions.answer.
    """
    texts = [question.text for question in request.questions]
    if not answers:
        raise QuestionError("answers is empty; to skip the question, send skipped instead")
    keyed: dict[str, str] = {}
    for key, answer in answers.items():
        text = _question_text(texts, key)
        if text in keyed:
            raise QuestionError(f"question {key!r} is answered twice")
        if not answer.strip():
            raise QuestionError("an answer is blank; leave that question out instead")
        keyed[text] = answer
    return keyed


def _question_text(texts: list[str], key: str) -> str:
    """The question text a key names: the text itself or its 1-based number."""
    if key in texts:
        return key
    if key.strip().isdecimal() and 1 <= int(key) <= len(texts):
        return texts[int(key) - 1]
    raise QuestionError(
        f"{key!r} isn't a question number from 1 to {len(texts)} or one of its exact texts"
    )


def _event_fields(question_id: str, request: QuestionRequest, route: str) -> dict[str, Any]:
    """A question event's fields: what a dialog shows."""
    tag = request.room
    room = {} if tag is None else {**asdict(tag), "note": ROOM_NOTE}
    return {
        **room,
        "id": question_id,
        "route": route,
        "asker": request.asker_name,
        "repo": request.repo_name,
        "questions": [_question_fields(question) for question in request.questions],
    }


def _question_fields(question: Question) -> dict[str, Any]:
    """One question as JSON: its text, header, options, multi-select and recommended option."""
    return {
        "question": question.text,
        "header": question.header,
        "options": [
            {"label": option.label, "description": option.description}
            for option in question.options
        ],
        "multi_select": question.is_multi_select,
        "recommended": question.recommended,
    }
