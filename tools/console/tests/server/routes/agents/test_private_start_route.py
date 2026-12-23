"""POST /api/agent/private-start: what reaches the daemon from the PC's own page."""

import pytest

START = "/api/agent/private-start"
GOOD = {
    "request": "0123456789abcdef0123456789abcdef",
    "repo": "C:\\repos\\app",
    "prompt": "Read my notes",
    "model": "local/qwen3",
}


async def test_a_good_body_reaches_the_daemon_with_no_sender(console):
    console.daemon.results["private_start"] = {"id": "s-1a2b3c4d", "prompt": "Read my notes"}
    body = {**GOOD, "name": " ", "allow": ["shell"]}
    response = await console.client.post(START, json=body, headers=console.page_headers())

    assert (response.status, await response.json()) == (200, {"agent": "s-1a2b3c4d"})
    assert console.daemon.requests == [("private_start", {**GOOD, "allow": ["shell"]})]


@pytest.mark.parametrize(
    "change",
    [{"sender": "main"}, {"model": ""}, {"allow": ["sudo"]}, {"prompt": " "}, {"request": "x"}],
)
async def test_bad_bodies_are_400_with_no_daemon_call(console, change):
    body = {**GOOD, **change}
    response = await console.client.post(START, json=body, headers=console.page_headers())

    assert response.status == 400
    assert console.daemon.requests == []
