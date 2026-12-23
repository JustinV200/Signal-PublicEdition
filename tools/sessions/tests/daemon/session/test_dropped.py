"""A queued prompt that can't be sent when its turn comes is reported as dropped."""

import asyncio
from pathlib import Path

import pytest
from support.fakes import fake_reply

pytestmark = pytest.mark.asyncio


async def test_a_stop_and_send_that_fails_reports_the_message_dropped(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon

    def reply(prompt: str, session_id: str) -> list:
        if prompt == "second":
            raise RuntimeError("the agent is closed")
        return [] if prompt == "first" else fake_reply(prompt, session_id)

    daemon.adapter.reply = reply
    made = await daemon.call("create_manager", repo=str(repo), prompt="hello")
    await daemon.wait_for_state(made["id"], "idle")
    session = daemon.manager.session(made["id"])
    await session.send("first")
    events = daemon.bus.subscribe("test")

    sent = await session.send("second", interrupt=True)

    async with asyncio.timeout(5):
        async for event in events:
            if event["type"] == "dropped":
                break
    events.close()
    assert (event["turn_ids"], event["reason"]) == ([sent.turn_id], "send_failed")
