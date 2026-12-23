"""POST /api/send: a "you" message at once, then one delivery result naming that message.

A queued message the daemon later drops gets a second delivery, `failed`; an
internal daemon error never reaches the feed (which the phone shares) in full.
"""

import asyncio

import pytest

from signal_console.agents.client import DAEMON_TROUBLE


async def _next_event(queue, name):
    while True:
        event_name, data = await asyncio.wait_for(queue.get(), 2)
        if event_name == name:
            return data


@pytest.mark.parametrize("case", ["sent", "queued", "refused", "internal", "malformed"])
async def test_send_shows_message_then_delivery(console, case):
    # The fake daemon starts down: the first send starts it (spawn), as in production.
    if case == "queued":
        console.daemon.send_result = {"turn_id": "t2", "queued": True}
    elif case == "refused":
        console.daemon.send_error = "no such agent"
    elif case == "internal":
        console.daemon.send_error = r"internal error in the sessions daemon: C:\secret\path"
    elif case == "malformed":
        console.daemon.send_result = "not an object"
    queue = console.services.events.subscribe()

    response = await console.client.post(
        "/api/send", json={"text": "status?"}, headers=console.page_headers()
    )
    message_id = (await response.json())["id"]

    message = await _next_event(queue, "message")
    assert (message["id"], message["role"], message["text"]) == (message_id, "you", "status?")
    delivery = await _next_event(queue, "delivery")
    assert delivery["messageId"] == message_id
    assert delivery["id"] != message_id  # ids are unique across event types
    assert console.daemon.spawns == 1  # down, then started once
    if case in ("sent", "queued"):
        assert delivery["status"] == case
        assert delivery["turnId"] == console.daemon.send_result["turn_id"]
        assert console.daemon.requests == [
            ("ensure_main", {}),
            ("send", {"id": "main-id", "prompt": "[Signal console] the owner: status?"}),
        ]
    if case == "queued":  # main stopped before it got there: the daemon's `dropped` event
        console.services.dispatcher.fail_dropped(["t2", "not-ours"], "stopped")
        dropped = await _next_event(queue, "delivery")
        assert (dropped["messageId"], dropped["status"]) == (message_id, "failed")
    elif case == "refused":
        assert delivery["status"] == "failed" and "no such agent" in delivery["error"]
    elif case == "internal":
        assert (delivery["status"], delivery["error"]) == ("failed", DAEMON_TROUBLE)
    elif case == "malformed":  # a bug, not a daemon error: the details stay in the log
        assert delivery["status"] == "failed" and "not an object" not in delivery["error"]
