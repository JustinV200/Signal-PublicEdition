"""A private agent's events: shown on the PC, written to no file, never sent to the phone."""

import asyncio

import pytest

from signal_console.agents import ConsoleRequest
from signal_console.agents.bridge.translate import console_events
from signal_console.server.events import EventHub
from signal_console.server.remote.handlers import remote_event

CANARY = "PELICAN-7731"
PRIVATE = {"id": "s-p", "name": CANARY, "is_private": True}
ORDINARY = {"id": "s-o", "name": "Ordinary"}


def test_nothing_of_a_private_agent_is_written_or_observed(tmp_path):
    path = tmp_path / "history.jsonl"
    hub = EventHub(path)
    observed = []
    hub.add_observer(lambda name, data: observed.append((name, data)))

    hub.publish("tree", {"tree": {"main": None, "managers": [PRIVATE, ORDINARY]}})
    # The owner's own typed message carries no flag; the hub knows the agent from the tree.
    hub.publish("message", {"id": "1", "role": "you", "agent": "s-p", "text": CANARY})
    line = {"type": "state", "agent": "s-p", "state": "idle", "private": True}
    for name, data in console_events(line):
        hub.publish(name, data)
    hub.publish("message", {"id": "2", "role": "you", "agent": "s-o", "text": "seen"})

    assert CANARY not in path.read_text(encoding="utf-8")
    assert CANARY not in str(observed)
    assert "seen" in path.read_text(encoding="utf-8")
    # A page opened during this run still shows the conversation.
    assert [data["id"] for name, data in hub.history()] == ["1", "2"]


def test_a_streamed_message_is_flagged():
    line = {
        "type": "message",
        "agent": "s-p",
        "private": True,
        "message_id": "m",
        "part": 0,
        "text": CANARY,
        "turn_id": None,
    }
    assert [data["private"] for _, data in console_events(line)] == [True]


def test_the_phone_is_sent_nothing_private():
    assert remote_event("message", {"text": CANARY, "private": True}) is None
    tree = {"main": None, "managers": [PRIVATE, ORDINARY]}
    assert CANARY not in str(remote_event("tree", {"tree": tree}))


@pytest.mark.parametrize("case", ["refused", "dropped"])
async def test_a_failed_send_to_a_private_agent_is_kept_nowhere(console, caplog, case):
    hub = console.services.events
    hub.publish("tree", {"tree": {"main": None, "managers": [PRIVATE]}})
    if case == "refused":
        console.daemon.send_error = f"the model choked on {CANARY}"
    else:
        console.daemon.send_result = {"turn_id": "t2", "queued": True}
    queue = hub.subscribe()

    async def deliveries(count):
        found = []
        while len(found) < count:
            name, data = await asyncio.wait_for(queue.get(), 2)
            if name == "delivery":
                found.append(data)
        return found

    console.services.dispatcher.submit(ConsoleRequest("hi", "hi", None, agent="s-p"))
    sent = await deliveries(1)
    if case == "dropped":
        console.services.dispatcher.fail_dropped(["t2"], "stopped")
        sent += await deliveries(1)

    assert all(data["agent"] == "s-p" and data["private"] for data in sent)
    assert all(remote_event("delivery", data) is None for data in sent)
    history = console.state_dir / "history.jsonl"
    assert not history.exists() or "delivery" not in history.read_text(encoding="utf-8")
    assert CANARY not in caplog.text
