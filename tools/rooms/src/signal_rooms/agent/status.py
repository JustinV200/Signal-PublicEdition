"""The rows and words of the room agent's status.

Part of agent/; service.py builds the reply around them.
"""

from collections.abc import Mapping

from signal_rooms.agent.rules import UNANSWERED_S
from signal_rooms.agent.runner import RoomRunner
from signal_rooms.agent.state import Row
from signal_rooms.chat import Message, over

DAMAGED = "This room's agent file is damaged, so nothing runs here."
DEFAULT_PAYER = {"runs_on": "asker", "member": None, "include": [], "exclude": []}


def open_asks(runner: RoomRunner, thread: tuple[Message, ...], now: float) -> list[Mapping]:
    """The asks of this stretch with no reply or stop yet, oldest first. One is `asking` while
    our own run waits on a person, or, run elsewhere, while its question item has no answer."""
    ended = over(thread)
    answered = {m.extra["question"] for m in thread if m.kind == "answer"}
    waiting_on = {m.ask for m in thread if m.kind == "question" and m.hash not in answered}
    rows = runner.state.rows()
    asking = runner.asking | waiting_on
    return [
        _ask_row(m, rows.get(m.hash), now - m.order_ts, asking)
        for m in thread
        if m.kind == "ask" and m.hash not in ended
    ]


def _ask_row(ask: Message, row: Row | None, age: float, asking: set[str]) -> Mapping:
    live = row is not None and row.state in ("running", "stopping")
    if age > UNANSWERED_S:
        state = "unanswered"
    elif row is not None and row.state == "waiting":
        state = "waiting"
    else:
        state = "asking" if ask.hash in asking else "working"
    return {
        "ask": ask.hash,
        "asker": ask.author,
        "runner": ask.runner,
        "since": ask.order_ts,
        "state": state,
        "run": row.run if live else None,
    }


def last_by(messages: list[Message]) -> dict | None:
    """Who and when, of the newest of `messages`."""
    if not messages:
        return None
    last = messages[-1]
    return {"by": last.author, "ts": last.ts}
