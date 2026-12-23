"""The daemon's loopback API closes bad requests without a reply and splits the two tokens."""

import asyncio
import json
import os
import threading

import pytest
from fakes.fake_link import FakeNetwork, make_install

from signal_rooms.daemon.api import Tokens, route_slots, start_server
from signal_rooms.daemon.api.route_slots import BUSY_TEXT, ROUTE_LIMIT
from signal_rooms.daemon.api.route_types import CONSOLE_ONLY, Route
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.service import RoomsService

TOKEN = "t" * 64
CONSOLE_TOKEN = "c" * 64
TOKENS = Tokens(TOKEN, CONSOLE_TOKEN)
BODY = b"{}"


def _request(method="POST", token=TOKEN, body=BODY, length=None, path="/status") -> bytes:
    auth = f"Authorization: Bearer {token}\r\n" if token else ""
    size = len(body) if length is None else length
    head = f"{method} {path} HTTP/1.1\r\nHost: x\r\n{auth}Content-Length: {size}\r\n\r\n"
    return head.encode() + body


async def _open(port: int, raw: bytes) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Send one request and leave the reply unread."""
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(raw)
    await writer.drain()
    return reader, writer


async def _send(port: int, raw: bytes) -> bytes:
    reader, writer = await _open(port, raw)
    reply = await asyncio.wait_for(reader.read(), 10)
    writer.close()
    return reply


@pytest.fixture
def context(tmp_path):
    install = make_install(FakeNetwork(), tmp_path, "Ann")
    service = RoomsService(
        install.identity,
        install.state_dir,
        lambda: install.link,
        lambda: {"restarts": 0, "relay_only": False},
    )
    return DaemonContext(install.identity, install.state_dir, service, lambda: install.link)


BAD_REQUESTS = {
    "no token": _request(token=""),
    "wrong token": _request(token="x" * 64),
    "token with a trailing byte": _request(token=TOKEN + "x"),
    "GET": _request(method="GET"),
    "body over 256 KiB": _request(length=300_000),
    "body not JSON": _request(body=b"nope"),
}


def test_bad_requests_get_no_reply_and_a_good_one_works(context):
    async def scenario():
        server = await start_server(context, TOKENS)
        try:
            for raw in BAD_REQUESTS.values():
                assert await _send(server.port, raw) == b""
            return await _send(server.port, _request())
        finally:
            await server.close()

    reply = asyncio.run(scenario())
    head, _, body = reply.partition(b"\r\n\r\n")
    assert head.startswith(b"HTTP/1.1 200")
    assert json.loads(body)["display_name"] == "Ann"


def test_cli_token_is_refused_on_a_console_only_route(context):
    table = {"/sign": Route("/sign", lambda ctx, body: {"signed": True}, CONSOLE_ONLY)}

    async def scenario():
        server = await start_server(context, TOKENS, table)
        try:
            cli = await _send(server.port, _request(path="/sign"))
            console = await _send(server.port, _request(token=CONSOLE_TOKEN, path="/sign"))
            return cli, console
        finally:
            await server.close()

    cli, console = asyncio.run(scenario())
    assert cli.startswith(b"HTTP/1.1 403")
    assert console.startswith(b"HTTP/1.1 200")


def _hanging(path: str, started: list, release: threading.Event) -> Route:
    """A route that notes each call in `started` and answers only once `release` is set."""

    def handler(ctx, body):
        started.append(path)
        release.wait()
        return {}

    return Route(path, handler)


async def _until_started(started: list, count: int) -> None:
    async with asyncio.timeout(10):
        while len(started) < count:
            await asyncio.sleep(0.01)


def test_hung_routes_never_block_another(context):
    started: list = []
    release = threading.Event()
    paths = [f"/hang{n}" for n in range(5)]
    table = {path: _hanging(path, started, release) for path in paths}
    table["/ok"] = Route("/ok", lambda ctx, body: {})
    # asyncio's own default pool, which the 40 calls must be able to outnumber
    shared_pool = min(32, (os.cpu_count() or 1) + 4)

    async def scenario():
        server = await start_server(context, TOKENS, table)
        try:
            for path in paths * 8:
                _, writer = await _open(server.port, _request(path=path))
                writer.close()  # the caller gives up; the handler keeps running
            await _until_started(started, shared_pool)
            return await asyncio.wait_for(_send(server.port, _request(path="/ok")), 5)
        finally:
            release.set()
            await server.close()

    assert asyncio.run(scenario()).startswith(b"HTTP/1.1 200")


def test_a_full_route_refuses_in_words_and_recovers(context, monkeypatch):
    monkeypatch.setattr(route_slots, "SLOT_WAIT_S", 0.05)
    started: list = []
    release = threading.Event()
    table = {"/hang": _hanging("/hang", started, release)}

    async def scenario():
        server = await start_server(context, TOKENS, table)
        request = _request(path="/hang")
        try:
            held = [await _open(server.port, request) for _ in range(ROUTE_LIMIT)]
            await _until_started(started, ROUTE_LIMIT)
            for _, writer in held:
                writer.close()  # the callers leave; their slots stay taken
            refused = await _send(server.port, request)
            ran = len(started)
            release.set()
            # This one has to wait for a slot to come free.
            monkeypatch.setattr(route_slots, "SLOT_WAIT_S", 5.0)
            return refused, ran, await _send(server.port, request)
        finally:
            release.set()
            await server.close()

    refused, ran, later = asyncio.run(scenario())
    head, _, body = refused.partition(b"\r\n\r\n")
    assert head.startswith(b"HTTP/1.1 400")
    assert json.loads(body) == {"error": BUSY_TEXT}
    assert ran == ROUTE_LIMIT  # the refused call's handler never ran
    assert later.startswith(b"HTTP/1.1 200")
