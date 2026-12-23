"""Which agent items count: only the ones signed by the member allowed to say them.

Part of chat/agent/. Who asked and who answered is always `author`, the key that signed the item;
no text decides it. Without these rules any member could post a line that reads as the room
agent's answer, or ask someone's PC for help in another member's run.
"""

from collections.abc import Sequence
from dataclasses import replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # only for the annotation: chat.thread imports this module
    from signal_rooms.chat.thread import Message

MAX_REQUESTS = 4  # per ask
MAX_ASKED = 5  # questions per ask


def _chain(message: "Message") -> tuple[int, str]:
    """An author's own order: the order their lines also keep in a thread."""
    return (message.aseq, message.hash)


def _requests(messages: Sequence["Message"], asks: dict) -> dict[str, "Message"]:
    """The counting requests by hash: signed by the ask's runner, the first few of an ask, and
    never to themselves."""
    counted: dict[str, Message] = {}
    per_ask: dict[str, int] = {}
    for m in sorted((m for m in messages if m.kind == "request"), key=_chain):
        ask = asks.get(m.ask)
        if ask is None or m.author != ask.runner or m.runner == m.author:
            continue
        if per_ask.get(m.ask, 0) < MAX_REQUESTS:
            per_ask[m.ask] = per_ask.get(m.ask, 0) + 1
            counted[m.hash] = m
    return counted


def _helps(messages: Sequence["Message"], requests: dict) -> dict[str, "Message"]:
    """The counting help by hash: signed by the member asked, the first of each request, with its
    `ask` filled in from the request."""
    counted: dict[str, Message] = {}
    helped: set[str] = set()
    for m in sorted((m for m in messages if m.kind == "help"), key=_chain):
        request = requests.get(m.request)
        if request is None or m.author != request.runner or m.request in helped:
            continue
        helped.add(m.request)
        counted[m.hash] = replace(m, ask=request.ask)
    return counted


def _asked(messages: Sequence["Message"], asks: dict) -> dict[str, "Message"]:
    """The counting questions by hash: signed by the ask's runner, the first few of an ask, one
    per question id."""
    counted: dict[str, Message] = {}
    ids: dict[str, set] = {}
    for m in sorted((m for m in messages if m.kind == "question"), key=_chain):
        ask = asks.get(m.ask)
        seen = ids.setdefault(m.ask, set())
        if ask is None or m.author != ask.runner or m.extra["q"] in seen:
            continue
        if len(seen) < MAX_ASKED:
            seen.add(m.extra["q"])
            counted[m.hash] = m
    return counted


def _said_by_asker(messages: Sequence["Message"], asks: dict, asked: dict) -> dict:
    """The counting stops and answers by hash: signed by the ask's author, the first stop of an
    ask and the first answer of a question. An answer gets its `ask` from the question."""
    counted: dict[str, Message] = {}
    done: set[tuple] = set()
    for m in sorted((m for m in messages if m.kind in ("stop", "answer")), key=_chain):
        question = asked.get(m.extra["question"]) if m.kind == "answer" else None
        if m.kind == "answer" and question is None:
            continue
        ask = asks.get(question.ask if question else m.ask)
        once = (m.kind, question.hash if question else m.ask)
        if ask is None or m.author != ask.author or once in done:
            continue
        done.add(once)
        counted[m.hash] = replace(m, ask=ask.hash)
    return counted


def over(thread: Sequence["Message"]) -> set[str]:
    """The asks that have ended: each with a reply or its asker's stop."""
    return {m.ask for m in thread if m.kind in ("reply", "stop")}


def is_over(thread: Sequence["Message"], ask_hash: str) -> bool:
    """Whether the ask has a reply or a stop."""
    return ask_hash in over(thread)


def without_forged(messages: list["Message"]) -> list["Message"]:
    """Drop every agent item that the member signing it may not say."""
    asks = {m.hash: m for m in messages if m.kind == "ask"}
    requests = _requests(messages, asks)
    helps = _helps(messages, requests)
    asked = _asked(messages, asks)
    by_asker = _said_by_asker(messages, asks, asked)

    def answers(reply: "Message") -> bool:
        ask = asks.get(reply.ask)
        return ask is not None and (reply.asker, reply.author) == (ask.author, ask.runner)

    kept = []
    for m in messages:
        if m.kind == "request":
            kept += [m] if m.hash in requests else []
        elif m.kind == "help":
            kept += [helps[m.hash]] if m.hash in helps else []
        elif m.kind == "question":
            kept += [m] if m.hash in asked else []
        elif m.kind in ("stop", "answer"):
            kept += [by_asker[m.hash]] if m.hash in by_asker else []
        elif m.kind != "reply" or answers(m):
            kept.append(m)
    return kept
