"""The asker's side: show this PC's owner what a room agent asks them, then post the answer.

Part of agent/questions/, on a thread of the agent worker. Only questions on asks we signed
are shown, and who is asking is the key that signed the question item. A question that no
longer qualifies (answered, stopped, cleared, its member gone) isn't polled, so sessions
closes it. After a restart the same item hash finds the same card.
"""

import logging
import time
from collections.abc import Callable
from typing import Any

from signal_rooms.agent.port import RoomPort, ids
from signal_rooms.agent.rules import UNANSWERED_S
from signal_rooms.chat import Message, answer_fields, is_answers, over
from signal_rooms.sessions_cli import SessionsCli
from signal_rooms.store import load_rooms

logger = logging.getLogger(__name__)


def _to_ask(thread: tuple[Message, ...], own: str, members: set[str], now: float) -> list[Message]:
    """The questions our owner still has to answer."""
    asks = {m.hash: m for m in thread if m.kind == "ask" and m.author == own}
    ended = over(thread)
    answered = {m.extra["question"] for m in thread if m.kind == "answer"}
    return [
        m
        for m in thread
        if m.kind == "question"
        and m.ask in asks
        and m.ask not in ended
        and m.hash not in answered
        and now - asks[m.ask].order_ts < UNANSWERED_S
        and m.author in members
    ]


class AskerQuestions:
    """Polls the questions of every member room."""

    def __init__(
        self,
        context: Any,
        port_of: Callable[[str], RoomPort],
        sessions: SessionsCli,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """`context` is the daemon's; `port_of` gives a room's RoomPort."""
        self._context = context
        self._port_of = port_of
        self._sessions = sessions
        self._clock = clock

    def tick(self) -> None:
        """One pass over the rooms we are in; one bad room never stops the others."""
        for entry in load_rooms(self._context.state_dir):
            if entry.status != "member":
                continue
            try:
                self.tick_room(entry.room_id, entry.name)
            except Exception:  # the room may not be open yet; the next pass may work
                logger.warning("agent: can't ask in room %s", entry.room_id[:8], exc_info=True)

    def tick_room(self, room_id: str, room_name: str) -> None:
        """Poll each open question of one room, and post what came back."""
        port = self._port_of(room_id)
        thread = port.agent_thread()
        if not any(m.kind == "question" for m in thread):
            return
        members = {m.key for m in port.members()}
        own = self._context.identity.identity_public_key
        for item in _to_ask(thread, own, members, self._clock()):
            state, answers = self._sessions.question(
                {
                    "key": item.hash,
                    "room": room_id,
                    "room_name": room_name,
                    "ask": item.ask,
                    "asker_id": ids(members)[item.author],
                    "asker_key": item.author,
                    "questions": item.extra["questions"],
                }
            )
            # A refused post still stores an item; the next pass gets the same answer again.
            if state != "open" and port.can_post():
                # An answer that isn't item-shaped would be skipped on reading, and posted again.
                answers = answers if answers and is_answers(answers) else None
                port.post("agent", answer_fields(item.hash, answers))
