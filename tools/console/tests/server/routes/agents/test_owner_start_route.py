"""The routes that start an unmarked manager: what reaches the daemon, and what the page hears."""

from dataclasses import replace

import pytest
from aiohttp.test_utils import TestClient, TestServer

from signal_console.server import SESSION_TOKEN_HEADER, build_app
from signal_console.server.services import SERVICES_KEY

START = "/api/agent/owner-start"
RESULT = "/api/agent/owner-start/result"
OPS = {START: "owner_start", RESULT: "owner_start_result"}
REQUEST = "0123456789abcdef0123456789abcdef"
AGENT = "s-1a2b3c4d"
GOOD = {"request": REQUEST, "repo": "C:\\repos\\app", "prompt": "Tidy the labels"}
NONSENSE = "The sessions daemon sent an answer that made no sense."


def _body(route):
    return GOOD if route == START else {"request": REQUEST}


def _reply(state, **extra):
    return {"request": REQUEST, "state": state, "agent": None, "error": None, **extra}


async def _post(console, route, body):
    console.services.bridge._refresh_wanted.clear()
    return await console.client.post(route, json=body, headers=console.page_headers())


@pytest.mark.parametrize(
    ("route", "body", "args"),
    [
        (START, GOOD, GOOD),
        (START, {**GOOD, "name": "  ", "kind": "life"}, {**GOOD, "kind": "life"}),
        (
            START,
            {**GOOD, "prompt": "  two\n\nlines  ", "name": "Labels", "kind": "read"},
            {**GOOD, "prompt": "  two\n\nlines  ", "name": "Labels", "kind": "read"},
        ),
        (START, {**GOOD, "prompt": "p" * 2000}, {**GOOD, "prompt": "p" * 2000}),
        (RESULT, {"request": REQUEST}, {"request": REQUEST}),
    ],
    ids=["plain", "blank name", "as typed", "longest prompt", "result"],
)
async def test_good_bodies_reach_the_daemon_as_sent(console, route, body, args):
    console.daemon.results[OPS[route]] = _reply("asking")
    response = await _post(console, route, body)
    assert response.status == 200
    assert console.daemon.requests == [(OPS[route], args)]


@pytest.mark.parametrize(
    ("route", "body"),
    [
        (START, {**GOOD, "room_text": "a" * 64}),
        (START, {**GOOD, "sender": "main-id"}),
        (START, {**GOOD, "model": "opus"}),
        (START, {**GOOD, "request": REQUEST.upper()}),
        (START, {**GOOD, "request": REQUEST + "\n"}),
        (START, {**GOOD, "request": None}),
        (START, {**GOOD, "repo": "  "}),
        (START, {**GOOD, "repo": "r" * 401}),
        (START, {**GOOD, "prompt": ""}),
        (START, {**GOOD, "prompt": "p" * 2001}),
        (START, {**GOOD, "prompt": ["a"]}),
        (START, {**GOOD, "name": "n" * 61}),
        (START, {**GOOD, "name": None}),
        (START, {**GOOD, "kind": "admin"}),
        (START, {**GOOD, "kind": ["code"]}),
        (RESULT, {}),
        (RESULT, {"request": REQUEST, "sender": "main-id"}),
    ],
)
async def test_bad_bodies_are_400_with_no_daemon_call(console, route, body):
    response = await _post(console, route, body)
    assert response.status == 400
    assert (await response.json())["error"]
    assert console.daemon.requests == []
    assert console.daemon.spawns == 0


@pytest.mark.parametrize(
    ("route", "reply", "expected"),
    [
        (START, _reply("asking"), {}),
        (START, _reply("started", agent=AGENT), {"agent": AGENT}),
        (RESULT, _reply("started", agent=AGENT, reason="denied"), {"agent": AGENT}),
        (RESULT, _reply("unknown"), {}),
        (RESULT, _reply("denied", reason="denied"), {"reason": "denied"}),
        (RESULT, _reply("denied", reason="no_answer"), {"reason": "no_answer"}),
        (START, _reply("denied", reason="no_window"), {"reason": "no_window"}),
        (RESULT, _reply("denied"), {}),
        (RESULT, _reply("denied", reason=["denied"]), {}),
        (RESULT, _reply("asking", agent="../main", extra="C:\\secret"), {}),
        (RESULT, _reply("failed", error="e" * 600), {"error": "e" * 500}),
    ],
)
async def test_a_good_reply_is_rebuilt_from_five_fields(console, route, reply, expected):
    console.daemon.results[OPS[route]] = reply
    response = await _post(console, route, _body(route))
    assert response.status == 200
    state = reply["state"]
    plain = {"request": REQUEST, "state": state, "reason": None, "agent": None, "error": ""}
    assert await response.json() == {**plain, **expected}
    assert console.services.bridge._refresh_wanted.is_set() == (state == "started")


@pytest.mark.parametrize("route", [START, RESULT])
@pytest.mark.parametrize(
    "reply",
    [
        "pong",
        None,
        {**_reply("asking"), "request": "f" * 32},
        _reply("waiting"),
        _reply(["asking"]),
        _reply("started"),
        _reply("started", agent="../main"),
    ],
    ids=["text", "nothing", "other id", "state", "state list", "no agent", "bad agent"],
)
async def test_an_odd_reply_is_502(console, route, reply):
    console.daemon.results[OPS[route]] = reply
    response = await _post(console, route, _body(route))
    assert (response.status, await response.json()) == (502, {"error": NONSENSE})
    assert len(console.daemon.requests) == 1


async def test_unknown_from_owner_start_is_502(console):
    console.daemon.results["owner_start"] = _reply("unknown")
    response = await _post(console, START, GOOD)
    assert (response.status, await response.json()) == (502, {"error": NONSENSE})


@pytest.mark.parametrize("route", [START, RESULT])
@pytest.mark.parametrize(
    ("daemon_words", "status", "words"),
    [
        ("A window is already open.", 409, "A window is already open."),
        ("internal error in the sessions daemon: C:\\secret", 502, "unexpected error"),
    ],
    ids=["refused", "internal"],
)
async def test_a_daemon_error_is_409_when_refused_else_502(
    console, route, daemon_words, status, words
):
    console.daemon.op_errors[OPS[route]] = daemon_words
    response = await _post(console, route, _body(route))
    assert response.status == status
    error = (await response.json())["error"]
    assert words in error and "secret" not in error
    assert len(console.daemon.requests) == 1  # never sent again by the server


@pytest.mark.parametrize("route", [START, RESULT])
async def test_a_plain_os_error_is_502_without_its_text(console, monkeypatch, route):
    calls = []

    async def broken(op, args):
        calls.append(op)
        raise ConnectionResetError("C:\\secret")

    monkeypatch.setattr(console.services.daemon, "call", broken)
    response = await _post(console, route, _body(route))
    assert response.status == 502
    assert "secret" not in await response.text()
    assert calls == [OPS[route]]


@pytest.mark.parametrize("route", [START, RESULT])
async def test_a_page_that_isnt_the_pcs_is_403(console, route):
    # Not just the phone's value: anything but PC_PAGE is refused.
    services = replace(console.services, page="a tablet")
    app = build_app(services, console.state_dir / "dist")
    assert app[SERVICES_KEY].page == "a tablet"
    async with TestClient(TestServer(app, host="127.0.0.1")) as client:
        headers = {
            "Origin": f"http://127.0.0.1:{client.port}",
            SESSION_TOKEN_HEADER: console.token,
        }
        response = await client.post(route, json=_body(route), headers=headers)
        assert response.status == 403
        assert "at the PC" in (await response.json())["error"]
    assert console.daemon.requests == []
    assert console.daemon.spawns == 0
