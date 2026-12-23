"""The phone door opens only for a valid remote.json, and `console phone` drives it locally."""

import json
import socket

import aiohttp
import pytest
from aiohttp.test_utils import TestClient, TestServer

from signal_console.local_api import PHONE_LOCAL_PATH
from signal_console.paths import LOCAL_KEY_HEADER
from signal_console.phone import RemoteConfig, save_remote_config
from signal_console.server import build_app
from signal_console.server.remote import IDENTITY_HEADER, PhoneAccess, PhoneDoor

from .conftest import HOST, LOGIN, drain_notes


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _door(console, config_path) -> PhoneDoor:
    access = PhoneAccess(console.services.events, console.state_dir / "phone")
    return PhoneDoor(console.services, access, console.state_dir / "dist", config_path)


async def _answers(port: int) -> bool:
    headers = {"Host": HOST, IDENTITY_HEADER: LOGIN}
    try:
        async with aiohttp.ClientSession() as session:
            await session.get(f"http://127.0.0.1:{port}/api/state", headers=headers)
    except aiohttp.ClientConnectorError:
        return False
    return True


@pytest.mark.parametrize(
    "content",
    [
        None,  # no file: the default
        "not json",
        json.dumps({"host": "pc.example.com", "login": LOGIN}),  # not a tailnet name
        json.dumps({"host": HOST, "login": "two words"}),
        json.dumps({"host": HOST, "login": "alex@"}),  # cut short, as `tailscale status` shows it
        json.dumps({"host": HOST, "login": LOGIN, "listenPort": 8790}),  # the local port
        json.dumps({"host": HOST, "login": LOGIN, "listenPort": True}),
    ],
)
async def test_door_stays_shut_without_a_valid_config(console, content):
    path = console.state_dir / "remote.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    door = _door(console, path)
    assert await door.reload() is None
    assert door.phone.config is None


async def test_console_phone_opens_pairs_and_closes_the_door(console):
    path = console.state_dir / "remote.json"
    port = _free_port()
    door = _door(console, path)
    local = build_app(console.services, console.state_dir / "dist", door)
    headers = {LOCAL_KEY_HEADER: console.services.local_key}
    queue = console.services.events.subscribe()

    async with TestClient(TestServer(local, host="127.0.0.1")) as client:

        async def ask(body):
            reply = await client.post(PHONE_LOCAL_PATH, json=body, headers=headers)
            return reply.status, await reply.json()

        assert (await ask({"op": "pair", "label": "Pixel"}))[0] == 409  # door shut
        save_remote_config(path, RemoteConfig(HOST, LOGIN, listen_port=port))
        assert await ask({"op": "reload"}) == (200, {"on": True, "host": HOST})
        assert await _answers(port)
        pair_link = (await ask({"op": "pair", "label": "Pixel"}))[1]["link"]
        browser_link = (await ask({"op": "link"}))[1]["link"]
        page_token = door.phone.sessions.log_in(browser_link.rpartition("#k=")[2])
        assert door.phone.sessions.is_session_token(page_token)
        path.unlink()  # console phone disable
        assert await ask({"op": "reload"}) == (200, {"on": False, "host": None})
        assert not door.phone.sessions.is_session_token(page_token)  # disable signs pages out
        assert not await _answers(port)
        # Read before the test server stops: its shutdown ends every event stream.
        notes = drain_notes(queue)
    await door.close()

    assert pair_link.startswith(f"https://{HOST}:8443/#pair=")
    assert browser_link.startswith(f"https://{HOST}:8443/#k=")
    assert notes == [
        f"Phone access is on for {HOST}.",
        "A one-time phone link was made on the PC (console phone link).",
        "Phone access is off.",
    ]


async def test_phone_door_serves_theme_fonts_and_nothing_else_beside_them(phone):
    fonts = phone.console.state_dir / "dist" / "fonts" / "inter"
    fonts.mkdir(parents=True)
    (fonts / "inter.woff2").write_bytes(b"font")
    (fonts / "OFL.txt").write_text("licence", encoding="utf-8")

    (phone.console.state_dir / "dist" / "other.woff2").write_bytes(b"not a theme font")

    async def status(path):
        return (await phone.client.get(path, headers=phone.headers())).status

    assert await status("/fonts/inter/inter.woff2") == 200
    assert await status("/other.woff2") == 404
    assert await status("/fonts/%2e%2e/other.woff2") == 404
    assert await status("/fonts/inter/OFL.txt") == 404
    assert await status("/index.html") == 404
