"""The phone door on its own loopback test server, sharing the `console` fixture's services.

Requests name the configured Tailscale host and login as Serve would; nothing
here touches Tailscale, the real .state or the real ports.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import pytest_asyncio
from aiohttp.test_utils import TestClient, TestServer

from signal_console.phone import RemoteConfig
from signal_console.server import SESSION_TOKEN_HEADER
from signal_console.server.remote import IDENTITY_HEADER, PhoneAccess, build_phone_app

HOST = "pc.tail1234.ts.net"
LOGIN = "owner@example.com"
CONFIG = RemoteConfig(HOST, LOGIN)
ORIGIN = CONFIG.origin
START_S = 1_800_000_000.0


@dataclass
class Phone:
    """The phone door under test, its parts, and a clock tests can move."""

    client: TestClient
    access: PhoneAccess
    console: Any  # the `console` fixture's Console
    now: list[float]

    def headers(self, *, token: str | None = None, is_post: bool = False) -> dict[str, str]:
        """What a request through Serve carries: Host, identity, and Origin and token if asked."""
        headers = {"Host": f"{HOST}:8443", IDENTITY_HEADER: LOGIN}
        if is_post:
            headers["Origin"] = ORIGIN
        if token is not None:
            headers[SESSION_TOKEN_HEADER] = token
        return headers

    async def sign_in(self) -> str:
        """A phone page session token, through the door's own login route."""
        key = self.access.sessions.issue_login_key()
        response = await self.client.post(
            "/api/login", json={"key": key}, headers=self.headers(is_post=True)
        )
        assert response.status == 200
        return (await response.json())["token"]


def drain_notes(queue: asyncio.Queue) -> list[str]:
    """The texts of the `note` events waiting on an EventHub queue, oldest first."""
    notes = []
    while not queue.empty():
        name, data = queue.get_nowait()
        notes += [data["text"]] if name == "note" else []
    return notes


@pytest_asyncio.fixture
async def phone(console) -> AsyncIterator[Phone]:
    now = [START_S]

    def clock() -> float:
        return now[0]

    # One fake for both clocks: tests move wall and monotonic time together.
    access = PhoneAccess(console.services.events, console.state_dir / "phone", clock, clock)
    access.config = CONFIG
    dist = console.state_dir / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "mobile.html").write_text("<p>phone page</p>", encoding="utf-8")
    (dist / "index.html").write_text("<p>desktop page</p>", encoding="utf-8")
    (dist / "assets" / "mobile.js").write_text("// js", encoding="utf-8")
    app = build_phone_app(console.services, access, CONFIG, dist)
    async with TestClient(TestServer(app, host="127.0.0.1")) as client:
        yield Phone(client, access, console, now)
