"""Pin, opened and read: each calls its daemon op and refreshes the tree; bad bodies call none."""

import pytest

AGENT = "s-1a2b3c4d"


@pytest.mark.parametrize(
    ("path", "body", "op", "args"),
    [
        (
            "/api/agent/pin",
            {"agent": AGENT, "pinned": True},
            "pin_agent",
            {"id": AGENT, "pinned": True},
        ),
        ("/api/agent/opened", {"agent": AGENT}, "note_interaction", {"id": AGENT}),
        ("/api/agent/read", {"agent": AGENT}, "mark_read", {"id": AGENT}),
        ("/api/agent/read", {}, "mark_read", {}),
    ],
    ids=["pin", "opened", "read one", "read all"],
)
async def test_pin_opened_and_read_call_the_daemon_and_refresh(console, path, body, op, args):
    console.services.bridge._refresh_wanted.clear()
    response = await console.client.post(path, json=body, headers=console.page_headers())
    assert response.status == 200
    assert console.daemon.requests == [(op, args)]
    assert console.services.bridge._refresh_wanted.is_set()


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/agent/pin", {"agent": AGENT}),
        ("/api/agent/pin", {"agent": AGENT, "pinned": "yes"}),
        ("/api/agent/pin", {"agent": "../x", "pinned": True}),
        ("/api/agent/opened", {}),
        ("/api/agent/read", {"agent": "bad id"}),
    ],
)
async def test_bad_bodies_are_400(console, path, body):
    response = await console.client.post(path, json=body, headers=console.page_headers())
    assert response.status == 400
    assert console.daemon.requests == []
