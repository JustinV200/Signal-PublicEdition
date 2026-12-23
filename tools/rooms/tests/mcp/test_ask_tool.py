"""ask_member_agent: an answer slower than one call can be picked up later."""

import asyncio
import json

from signal_rooms.daemon import DaemonError
from signal_rooms.mcp.tools import RoomTools


class SlowClient:
    """An ask that stays `working` until `done` is set; one poll fails on the way."""

    def __init__(self) -> None:
        self.done, self.sent, self.polls = False, 0, 0

    def call(self, path: str, body: dict, timeout_s: float = 0) -> dict:
        if path == "/code/ask/send":
            self.sent += 1
            return {"ask": "e" * 32}
        self.polls += 1
        if self.polls == 2:
            raise DaemonError("the member is away")
        state = "done" if self.done else "working"
        return {"state": state, "text": "the answer" if self.done else None}


def _data(text: str) -> dict:
    return json.loads(text.split("<untrusted_room_content>")[1].split("</")[0])


def test_a_slow_answer_can_be_picked_up_later(tmp_path):
    client, now = SlowClient(), [0.0]

    async def sleep(seconds: float) -> None:
        now[0] += seconds

    tools = RoomTools(client, tmp_path, {}, clock=lambda: now[0], sleep=sleep)
    who = {"room": "ab" * 32, "member": "cd" * 32}

    first = _data(asyncio.run(tools.ask_member_agent(**who, question="why?")))
    assert first["state"] == "working" and first["ask"] == "e" * 32
    assert now[0] == 60

    client.done = True
    later = _data(asyncio.run(tools.ask_member_agent(**who, ask=first["ask"])))
    assert later["text"] == "the answer"
    assert client.sent == 1
