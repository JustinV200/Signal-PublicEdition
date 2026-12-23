"""The subscribe stream over real IPC: snapshot then live events in order, and the token check."""

import asyncio
import time
from pathlib import Path

import pytest
from support.fakes import fake_reply

from claude_sessions.agents import AssistantText, TextDelta, TurnEnded

pytestmark = pytest.mark.asyncio

EVENT_TIMEOUT_S = 2.0
# Acceptance (m1-d02): deltas reach a subscriber within 100 ms.
MAX_DELTA_LATENCY_S = 0.1
POLL_S = 0.01


def streamed_reply(prompt: str, session_id: str) -> list:
    """Two deltas, then the whole message that replaces them, then a successful turn end."""
    message_id = f"msg-{prompt}"
    return [
        TextDelta(message_id, "Hel"),
        TextDelta(message_id, "lo"),
        AssistantText("Hello", message_id),
        TurnEnded(session_id, "Hello", False, None, 0.1),
    ]


def cut_off_reply(prompt: str, session_id: str) -> list:
    """ "first" answers normally; "stop" hangs mid-reply; "fail" fails mid-reply, then the
    agent writes again by itself."""
    if prompt == "first":
        return fake_reply(prompt, session_id)
    cut = [TextDelta("m1", "Hel")]
    if prompt == "stop":
        return cut
    return [*cut, TurnEnded(session_id, "", True, "boom", None), AssistantText("later", "m2")]


async def _next(stream) -> dict:
    return await asyncio.wait_for(anext(stream), EVENT_TIMEOUT_S)


async def test_a_subscriber_gets_the_snapshot_then_live_events_in_order(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    daemon.adapter.reply = streamed_reply
    agent_id = (await daemon.call("start", repo=str(repo), prompt="first"))["id"]
    await daemon.wait_for_state(agent_id, "idle")
    stream = daemon.subscribe("console")
    try:
        snapshot, history = await _next(stream), await _next(stream)
        started = time.monotonic()
        sent = await daemon.call("send", id=agent_id, prompt="second")
        live, delta_times = [], []
        while len(live) < 6:
            live.append(await _next(stream))
            delta_times += [time.monotonic() - started] if live[-1]["type"] == "delta" else []
    finally:
        await stream.aclose()
    # Hanging up ends the daemon's side of the stream too: the bus holds no subscriber.
    bus = daemon.manager._deps.bus
    deadline = time.monotonic() + EVENT_TIMEOUT_S
    while bus._subscriptions and time.monotonic() < deadline:
        await asyncio.sleep(POLL_S)
    assert not bus._subscriptions

    assert snapshot["tree"]["managers"][0]["id"] == agent_id
    # The finished reply shows once: its whole text replaced the deltas.
    assert [m["text"] for m in history["messages"]] == ["Hello"]
    assert (history["agent"], history["streaming"]) == (agent_id, None)
    kinds = [event["type"] for event in live]
    assert kinds == ["state", "delta", "delta", "message", "state", "note"]
    assert [event["seq"] for event in live] == list(range(history["seq"] + 1, history["seq"] + 7))
    assert "".join(event["text"] for event in live[1:3]) == live[3]["text"] == "Hello"
    assert {(event["message_id"], event["part"]) for event in live[1:4]} == {("msg-second", 0)}
    assert len({event["turn_id"] for event in live}) == 1 and live[0]["turn_id"]
    assert sent["state"] == "working" and max(delta_times) < MAX_DELTA_LATENCY_S


@pytest.mark.parametrize(
    ("prompt", "kinds", "end_state"),
    [
        # The turn's events, then the agent's own (id-less) turn: state and message.
        ("fail", ["state", "delta", "message", "state", "note", "state", "message"], "error"),
        ("stop", ["state", "delta", "message", "state"], "stopped"),
    ],
)
async def test_a_cut_off_reply_and_its_end_carry_the_turn_id_which_is_then_cleared(
    fake_adapter_daemon, repo: Path, prompt: str, kinds: list[str], end_state: str
) -> None:
    daemon = fake_adapter_daemon
    daemon.adapter.reply = cut_off_reply
    agent_id = (await daemon.call("start", repo=str(repo), prompt="first"))["id"]
    await daemon.wait_for_state(agent_id, "idle")
    stream = daemon.subscribe("console")
    try:
        for _ in range(2):  # Skip the snapshot and history.
            await _next(stream)
        await daemon.call("send", id=agent_id, prompt=prompt)
        live = [await _next(stream), await _next(stream)]  # "working", then the "Hel" delta.
        if prompt == "stop":
            await daemon.call("stop", id=agent_id)
        while len(live) < len(kinds):
            live.append(await _next(stream))
    finally:
        await stream.aclose()

    assert [event["type"] for event in live] == kinds
    cut, ended = live[2], live[3]
    assert (cut["text"], cut["interrupted"], ended["state"]) == ("Hel", True, end_state)
    # interrupt, state and note all come before end_turn, so they keep the turn's id ...
    turn_id = live[0]["turn_id"]
    assert turn_id and all(event["turn_id"] == turn_id for event in live[:5])
    # ... and end_turn clears it: the agent's own later turn has none.
    assert all(event["turn_id"] is None for event in live[5:])
    assert daemon.manager._get(agent_id)._events.turn_id is None


@pytest.mark.parametrize("token", [None, "wrong"], ids=["no-token", "wrong-token"])
async def test_a_subscribe_without_the_token_gets_one_error_and_is_closed(
    daemon, token: str | None
) -> None:
    replies = await daemon.raw(daemon.request_line("subscribe", {"client": "console"}, token))

    assert len(replies) == 1 and replies[0]["ok"] is False
