"""Build and parse the fields of agent items. Peer fields are untrusted.

Part of chat/agent/. An ask is `{"kind": "ask", "text", "runner"}` and a reply is `{"kind":
"reply", "text", "ask", "asker"}`. A runner's agent asks another member's PC for help with
`{"kind": "request", "ask", "to", "text"}`, answered by `{"kind": "help", "request", "text"}`.
The asker stops a run with `{"kind": "stop", "ask"}`. The runner's agent asks the asker with
`{"kind": "question", "ask", "q", "questions"}`, answered by `{"kind": "answer", "question",
"answers"}`; these three carry no `text`.
"""

from dataclasses import dataclass

from signal_rooms.chat.agent.questions import is_answers, is_asked
from signal_rooms.chat.text import MAX_AGENT_TEXT_BYTES, MAX_CHAT_BYTES, text_problem
from signal_rooms.checks import is_hex

# TODO: receivers keep chat and agent items whose fields break these schemas, because the content
# judge has no per-type hook; they're skipped (and counted) when a thread is built.
_ASK_KEYS = frozenset({"kind", "text", "runner"})
_REPLY_KEYS = frozenset({"kind", "text", "ask", "asker"})
_REQUEST_KEYS = frozenset({"kind", "text", "ask", "to"})
_HELP_KEYS = frozenset({"kind", "text", "request"})
_STOP_KEYS = frozenset({"kind", "ask"})
_QUESTION_KEYS = frozenset({"kind", "ask", "q", "questions"})
_ANSWER_KEYS = frozenset({"kind", "question", "answers"})


@dataclass(frozen=True)
class AgentFields:
    """A parsed agent item: `ask` is set for replies and requests, `asker` for replies, `runner`
    for asks and requests (the member asked for help), `request` for help. Stops, questions and
    answers have no text; `extra` holds a question's `q` and `questions`, or an answer's
    `question` and `answers`."""

    kind: str
    text: str | None
    ask: str | None
    asker: str | None
    runner: str | None = None
    request: str | None = None
    extra: dict | None = None


def stop_fields(ask: str) -> dict:
    """The fields of the asker's stop of the run for `ask`."""
    return {"kind": "stop", "ask": ask}


def question_fields(ask: str, q: str, questions: list) -> dict:
    """The fields of the runner's agent asking the asker, in the run for `ask`."""
    return {"kind": "question", "ask": ask, "q": q, "questions": questions}


def answer_fields(question: str, answers: dict | None) -> dict:
    """The fields of the answer to the question item `question`; None: skipped."""
    return {"kind": "answer", "question": question, "answers": answers}


def _parse_textless(kind: object, fields: dict) -> AgentFields | None:
    """The items without text."""
    keys = set(fields)
    if kind == "stop" and keys == _STOP_KEYS and is_hex(fields["ask"]):
        return AgentFields("stop", None, fields["ask"], None)
    if kind == "question" and keys == _QUESTION_KEYS and is_hex(fields["ask"]):
        extra = {"q": fields["q"], "questions": fields["questions"]}
        if is_asked(extra["q"], extra["questions"]):
            return AgentFields("question", None, fields["ask"], None, extra=extra)
    if kind == "answer" and keys == _ANSWER_KEYS:
        extra = {"question": fields["question"], "answers": fields["answers"]}
        if is_hex(extra["question"]) and is_answers(extra["answers"]):
            return AgentFields("answer", None, None, None, extra=extra)
    return None


def reply_fields(text: str, ask: str, asker: str) -> dict:
    """The fields of one reply part to the ask `ask` by `asker`; `text` from `agent_parts`."""
    return {"kind": "reply", "text": text, "ask": ask, "asker": asker}


def request_fields(ask: str, to: str, text: str) -> dict:
    """The fields of a request for help from member `to`, made while running the ask `ask`."""
    return {"kind": "request", "ask": ask, "to": to, "text": text}


def help_fields(request: str, text: str) -> dict:
    """The fields of the answer to the request item `request`."""
    return {"kind": "help", "request": request, "text": text}


def parse_agent(fields: object) -> AgentFields | None:
    """Parsed agent fields, or None for anything that isn't a well-formed agent item."""
    if not isinstance(fields, dict):
        return None
    kind, text = fields.get("kind"), fields.get("text")
    if kind in ("stop", "question", "answer"):
        return _parse_textless(kind, fields)
    if kind == "ask" and set(fields) == _ASK_KEYS:
        ok = text_problem(text, MAX_CHAT_BYTES) is None and is_hex(fields["runner"])
        return AgentFields("ask", text, None, None, fields["runner"]) if ok else None
    if text_problem(text, MAX_AGENT_TEXT_BYTES) is not None:
        return None
    if kind == "reply" and set(fields) == _REPLY_KEYS:
        ask, asker = fields["ask"], fields["asker"]
        if is_hex(ask) and is_hex(asker):
            return AgentFields("reply", text, ask, asker)
    if kind == "request" and set(fields) == _REQUEST_KEYS:
        ask, to = fields["ask"], fields["to"]
        if is_hex(ask) and is_hex(to):
            return AgentFields("request", text, ask, None, to)
    if kind == "help" and set(fields) == _HELP_KEYS and is_hex(fields["request"]):
        return AgentFields("help", text, None, None, request=fields["request"])
    return None
