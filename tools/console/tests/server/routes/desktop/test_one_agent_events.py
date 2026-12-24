"""GET /api/desktop/events?agent=: only that agent's events, and never counted as a viewer."""

import asyncio
import json

import aiohttp
import pytest

from signal_console.paths import DESKTOP_KEY_HEADER
from signal_console.server.routes.desktop import events

MINE, OTHER = "s-1", "s-2"
OF_AN_AGENT = (
    "message",
    "delivery",
    "delta",
    "tool",
    "turn_end",
    "approval",
    "approval_resolved",
    "question",
    "question_resolved",
)


def _headers(console) -> dict[str, str]:
    console.services.desktop_key.enable()
    return {DESKTOP_KEY_HEADER: console.services.desktop_key.path.read_text()}


async def _next_event(response) -> tuple[str, dict] | None:
    """The next event, or None once the stream has ended."""
    name = ""
    while line := (await asyncio.wait_for(response.content.readline(), 2)).decode():
        if line.startswith("event: "):
            name = line.removeprefix("event: ").strip()
        elif line.startswith("data: "):
            return name, json.loads(line.removeprefix("data: "))
    return None


@pytest.mark.parametrize("name", OF_AN_AGENT)
def test_only_the_agents_own_events_pass(name):
    shape = events.events_of(MINE)
    data = {"id": "e", "agent": MINE, "at": "2026-01-01T00:00:00.000+00:00", "isNamed": True}
    assert shape(name, data) == events.desktop_event(name, data) is not None
    assert shape(name, data | {"agent": OTHER}) is None
    del data["agent"]  # the owner's message to main names no agent
    assert shape(name, data) is None


def test_the_tree_is_cut_to_the_agent_and_empty_once_it_is_gone():
    shape = events.events_of(MINE)
    others = {"main": {"id": "main"}, "managers": [{"id": OTHER}]}
    mine = {"main": {"id": "main"}, "managers": [{"id": OTHER}, {"id": MINE}]}
    assert [node["id"] for node in shape("tree", {"tree": mine})["agents"]] == [MINE]
    assert shape("tree", {"tree": others}) == {"agents": []}
    assert shape("daemon", {"up": True}) == {"up": True}
    assert shape("full_auto", {"on": True}) == {"on": True}


async def test_it_streams_uncounted_and_ends_at_shutdown(console):
    hub = console.services.events
    counts = []
    hub._on_listeners_changed = counts.append
    hub.publish("message", {"id": "m-1", "agent": OTHER, "text": "kept, not for it"})
    hub.publish("message", {"id": "m-2", "agent": MINE, "text": "kept"})
    url = f"/api/desktop/events?agent={MINE}"
    async with console.client.get(url, headers=_headers(console)) as shell:
        assert (await _next_event(shell))[0] == "state"
        assert (await _next_event(shell))[1]["id"] == "m-2"  # the replay is filtered too
        hub.publish("delivery", {"id": "d-1", "agent": OTHER})
        hub.publish("delivery", {"id": "d-2", "agent": MINE})
        assert await _next_event(shell) == ("delivery", {"id": "d-2", "agent": MINE})
        assert hub.listener_count == 0
        hub.close()
        assert await _next_event(shell) is None
    assert counts == []


async def test_it_ends_with_its_key(console, monkeypatch):
    monkeypatch.setattr(events, "KEY_CHECK_S", 0.01)
    url = f"/api/desktop/events?agent={MINE}"
    async with console.client.get(url, headers=_headers(console)) as shell:
        assert (await _next_event(shell))[0] == "state"
        console.services.desktop_key.disable()
        with pytest.raises(aiohttp.ClientPayloadError):  # cut off, not ended
            await _next_event(shell)


async def test_a_bad_id_or_key_opens_no_stream(console):
    headers = _headers(console)
    for query in ("agent=", "agent=../x"):
        reply = await console.client.get(f"/api/desktop/events?{query}", headers=headers)
        assert reply.status == 400
    reply = await console.client.get(
        f"/api/desktop/events?agent={MINE}", headers=console.page_headers()
    )
    assert reply.status == 403
