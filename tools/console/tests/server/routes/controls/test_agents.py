"""The agent routes: each checked body becomes exactly the daemon ops it names; a bad one none."""

import asyncio

import pytest

PROMPT = "[Signal console] the owner: hi"
AGENT = "s-1a2b3c4d"


@pytest.mark.parametrize(
    ("path", "body", "status", "expected"),
    [
        (
            "/api/agent/send",
            {"agent": AGENT, "text": "hi", "mode": "stop"},
            202,
            [("stop_and_send", {"id": AGENT, "prompt": PROMPT})],
        ),
        (
            "/api/agent/send",
            {"text": "hi"},  # no agent: main, found or started first
            202,
            [("ensure_main", {}), ("send", {"id": "main-id", "prompt": PROMPT})],
        ),
        ("/api/agent/clear", {"agent": AGENT}, 200, [("clear", {"id": AGENT})]),
        ("/api/agent/restart", {"agent": AGENT}, 200, [("restart", {"id": AGENT})]),
        ("/api/agent/start-main", {}, 200, [("ensure_main", {})]),
        (
            "/api/approve",
            {"id": "a-0123abcd", "allow": True},
            200,
            [("approve", {"id": "a-0123abcd", "allow": True})],
        ),
        ("/api/full-auto", {"on": True}, 200, [("set_full_auto", {"on": True})]),
        ("/api/agent/send", {"text": "hi", "mode": "later"}, 400, []),
        ("/api/agent/send", {"agent": "../main", "text": "hi"}, 400, []),
        ("/api/agent/clear", {}, 400, []),
        ("/api/approve", {"id": "a-0123abcd", "allow": "yes"}, 400, []),
        ("/api/approve", {"id": "anything", "allow": True}, 400, []),
        ("/api/full-auto", {"on": 1}, 400, []),
        ("/api/throttled-mode", {}, 400, []),
        ("/api/throttled-mode", {"on": True, "agents": 101}, 400, []),
    ],
)
async def test_agent_route_calls_its_daemon_ops(console, path, body, status, expected):
    response = await console.client.post(path, json=body, headers=console.page_headers())
    assert response.status == status
    for _ in range(200):  # a send is delivered in the background
        if len(console.daemon.requests) >= len(expected):
            break
        await asyncio.sleep(0.01)
    assert console.daemon.requests == expected


async def test_throttled_mode_reaches_every_page_and_an_old_daemon_is_a_502(console):
    queue = console.services.events.subscribe()
    view = {"on": True, "agents": 3, "working": 1, "waiting": 0}
    console.daemon.results["throttled_mode"] = view
    url, headers = "/api/throttled-mode", console.page_headers()
    reply = await console.client.post(url, json={"on": True, "agents": 3}, headers=headers)
    assert (reply.status, await reply.json()) == (200, view)
    assert console.daemon.requests == [("throttled_mode", {"on": True, "agents": 3})]
    assert await asyncio.wait_for(queue.get(), 2) == ("throttled_mode", view)
    assert ("throttled_mode", view) in console.services.bridge.view.replay()
    assert await (await console.client.get(url, headers=headers)).json() == view

    console.daemon.op_errors["throttled_mode"] = "unknown op 'throttled_mode'"
    assert (await console.client.get(url, headers=headers)).status == 502


async def test_full_auto_reaches_every_page(console):
    queue = console.services.events.subscribe()
    await console.client.post("/api/full-auto", json={"on": True}, headers=console.page_headers())
    assert await asyncio.wait_for(queue.get(), 2) == ("full_auto", {"on": True})
    assert ("full_auto", {"on": True}) in console.services.bridge.view.replay()
    name, note = await asyncio.wait_for(queue.get(), 2)
    assert (name, note["text"]) == ("note", "Full auto turned on from the PC.")
