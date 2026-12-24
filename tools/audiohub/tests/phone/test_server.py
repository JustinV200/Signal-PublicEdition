"""Tests for PhoneServer's security boundary: token link, session cookie, Host, login and Origin.

A real server on a free loopback port and a real aiohttp client, so the
cookie attributes, handshake refusals and close codes are the ones a phone
browser would see.
"""

import asyncio
import contextlib

import aiohttp
import pytest
from multidict import CIMultiDict

from audiohub.config import PhoneSettings
from audiohub.phone import (
    COOKIE_NAME,
    REPLACED_CLOSE_CODE,
    PhoneLink,
    PhoneServer,
    session_cookie_value,
)

TAILNET_HOST = "pc.tail1234.ts.net"
OWNER = "you@example.com"
OTHER = "other@example.com"
LOGIN = "Tailscale-User-Login"
FORWARDED = ("X-Forwarded-Host", TAILNET_HOST)  # Serve always adds it
USE_TOKEN = object()  # stands for "the running server's raw token" in parametrize


@contextlib.asynccontextmanager
async def running_phone(tmp_path, owner_login=""):
    settings = PhoneSettings(port=0, allowed_hosts=(TAILNET_HOST,), owner_login=owner_login)
    server = PhoneServer(PhoneLink(), settings, token_path=tmp_path / "phone-token")
    async with server, aiohttp.ClientSession() as http:
        yield server, http


def _base(server) -> str:
    return f"http://127.0.0.1:{server.port}"


def _headers(server, cookie=None, origin=None, host=None) -> dict[str, str]:
    """Browser-like headers: the valid cookie and local Origin unless told otherwise."""
    cookie = session_cookie_value(server.token) if cookie is None else cookie
    cookie = server.token if cookie is USE_TOKEN else cookie
    origin = _base(server) if origin is None else origin
    headers = {"Cookie": f"{COOKIE_NAME}={cookie}"} if cookie else {}
    if origin:
        headers["Origin"] = origin
    if host:
        headers["Host"] = host
    return headers


@pytest.mark.asyncio
async def test_token_link_sets_a_strict_session_cookie_then_redirects(tmp_path):
    async with running_phone(tmp_path) as (server, http):
        assert (tmp_path / "phone-token").read_text() == server.token
        response = await http.get(f"{_base(server)}/?token={server.token}")
        assert response.status == 200
        assert 'http-equiv="refresh" content="0;url=/"' in await response.text()
        cookie = response.cookies[COOKIE_NAME]
        assert cookie.value == session_cookie_value(server.token) != server.token
        assert cookie["httponly"] and cookie["secure"] and cookie["samesite"] == "Strict"
        page = await http.get(f"{_base(server)}/", headers=_headers(server))
        assert page.status == 200
        assert "<title>audiohub phone</title>" in await page.text()
    assert not (tmp_path / "phone-token").exists()


@pytest.mark.parametrize("path", ["/?token=wrong", "/", "/app.js"])
@pytest.mark.asyncio
async def test_page_needs_the_token_or_the_cookie(tmp_path, path):
    async with running_phone(tmp_path) as (server, http):
        response = await http.get(f"{_base(server)}{path}")
        assert response.status == 403
        assert response.headers.get("Connection", "").lower() == "close"


@pytest.mark.parametrize(
    "overrides",
    [
        {"cookie": ""},
        {"cookie": "0" * 64},
        {"cookie": USE_TOKEN},  # the cookie is an HMAC, never the token itself
        {"origin": ""},
        {"origin": "https://evil.example"},
        {"origin": f"http://{TAILNET_HOST}"},  # the tailnet is reached over HTTPS only
        {"origin": "http://127.0.0.1:1"},  # another local app; cookies ignore ports
        {"host": "evil.example"},  # DNS rebinding
    ],
    ids=[
        "no-cookie",
        "wrong-cookie",
        "raw-token",
        "no-origin",
        "foreign-origin",
        "http",
        "other-local-port",
        "host",
    ],
)
@pytest.mark.asyncio
async def test_socket_is_refused_without_the_cookie_or_from_elsewhere(tmp_path, overrides):
    async with running_phone(tmp_path) as (server, http):
        with pytest.raises(aiohttp.WSServerHandshakeError) as refusal:
            await http.ws_connect(f"{_base(server)}/ws", headers=_headers(server, **overrides))
        assert refusal.value.status == 403


@pytest.mark.parametrize("host", [None, TAILNET_HOST])
@pytest.mark.asyncio
async def test_socket_opens_locally_and_through_tailscale(tmp_path, host):
    # The local link needs no owner_login.
    async with running_phone(tmp_path, OWNER if host else "") as (server, http):
        origin = f"https://{host}" if host else None
        headers = _headers(server, origin=origin, host=host)
        if host:
            headers |= {LOGIN: OWNER, FORWARDED[0]: FORWARDED[1]}
        async with http.ws_connect(f"{_base(server)}/ws", headers=headers) as socket:
            assert await socket.receive_json(timeout=1) == {"type": "mic", "on": True}


def _served(server, host, extra) -> CIMultiDict:
    """A request with a valid cookie and matching Origin, plus `extra` (name, value) pairs."""
    is_tailnet = host == TAILNET_HOST
    authority = host if is_tailnet else f"{host}:{server.port}"
    origin = f"{'https' if is_tailnet else 'http'}://{authority}"
    headers = CIMultiDict(_headers(server, origin=origin, host=authority))
    headers.extend(extra)
    return headers


@pytest.mark.parametrize(
    ("owner_login", "host", "extra"),
    [
        (OWNER, TAILNET_HOST, [(LOGIN, OTHER), FORWARDED]),
        (OWNER, TAILNET_HOST, [FORWARDED]),
        (OWNER, TAILNET_HOST, []),
        (OWNER, TAILNET_HOST, [(LOGIN, OWNER.upper()), FORWARDED]),
        ("", TAILNET_HOST, [FORWARDED]),
        ("", TAILNET_HOST, [(LOGIN, ""), FORWARDED]),
        (OWNER, "127.0.0.1", [(LOGIN, OTHER), FORWARDED]),
        (OWNER, "127.0.0.1", [FORWARDED]),
        (OWNER, "localhost", [("x-forwarded-proto", "https")]),
        (OWNER, "127.0.0.1", [(LOGIN, OTHER)]),
        (OWNER, TAILNET_HOST, [(LOGIN, OWNER), (LOGIN, OTHER), FORWARDED]),
    ],
    ids=[
        "other-login",
        "no-login",
        "no-headers",
        "login-case",
        "unset-no-header",
        "unset-empty-header",
        "local-host-forwarded-other",
        "local-host-forwarded-no-login",
        "localhost-forwarded",
        "local-host-other-login",
        "two-logins",
    ],
)
@pytest.mark.asyncio
async def test_only_the_owners_login_gets_in_through_tailscale(tmp_path, owner_login, host, extra):
    async with running_phone(tmp_path, owner_login) as (server, http):
        headers = _served(server, host, extra)
        link = await http.get(f"{_base(server)}/?token={server.token}", headers=headers)
        assert link.status == 403
        assert COOKIE_NAME not in link.cookies
        assert "[phone] owner_login" in await link.text()
        with pytest.raises(aiohttp.WSServerHandshakeError) as refusal:
            await http.ws_connect(f"{_base(server)}/ws", headers=headers)
        assert refusal.value.status == 403


@pytest.mark.asyncio
async def test_the_owner_opens_the_link_and_the_socket_through_tailscale(tmp_path):
    async with running_phone(tmp_path, OWNER) as (server, http):
        headers = _served(server, TAILNET_HOST, [(LOGIN, OWNER), FORWARDED])
        link = await http.get(f"{_base(server)}/?token={server.token}", headers=headers)
        assert link.status == 200
        assert COOKIE_NAME in link.cookies
        async with http.ws_connect(f"{_base(server)}/ws", headers=headers) as socket:
            assert await socket.receive_json(timeout=1) == {"type": "mic", "on": True}


@pytest.mark.parametrize("path", ["/", "/no-such-page"])
@pytest.mark.asyncio
async def test_a_refused_requests_trailer_cannot_log_in_the_next_one(tmp_path, path):
    # aiohttp answers an unknown Expect with a 417 before the guard runs, and its parser
    # adds a chunked request's trailers to the next request's headers on the connection.
    async with running_phone(tmp_path, OWNER) as (server, _):
        through_serve = f"Host: {TAILNET_HOST}\r\n{FORWARDED[0]}: {FORWARDED[1]}\r\n"
        smuggle = (
            f"GET {path} HTTP/1.1\r\n{through_serve}Expect: zzz\r\n"
            f"Transfer-Encoding: chunked\r\n\r\n0\r\n{LOGIN}: {OWNER}\r\n\r\n"
        )
        link = f"GET /?token={server.token} HTTP/1.1\r\n{through_serve}\r\n"
        reader, writer = await asyncio.open_connection("127.0.0.1", server.port)
        writer.write(smuggle.encode())
        first = await asyncio.wait_for(reader.readuntil(b"Unknown Expect: zzz"), timeout=1)
        writer.write(link.encode())
        second = b""
        with contextlib.suppress(ConnectionError):  # writing to a closed connection can reset it
            second = await asyncio.wait_for(reader.read(4096), timeout=1)
        writer.close()
        assert first.startswith(b"HTTP/1.1 417")
        assert second == b""  # closed, so no 200 and no cookie
        assert b"Connection: close" in first


@pytest.mark.parametrize(
    "send",
    [
        lambda socket: socket.send_str("hello"),
        lambda socket: socket.send_str('{"type": "played", "id": true}'),
        lambda socket: socket.send_bytes(b"\x00"),  # half an int16 sample
        lambda socket: socket.send_bytes(b"\x00" * (64 * 1024)),  # over the size cap
    ],
    ids=["not-json", "bad-ack", "odd-bytes", "oversized"],
)
@pytest.mark.asyncio
async def test_first_bad_message_closes_the_socket(tmp_path, send):
    async with (
        running_phone(tmp_path) as (server, http),
        http.ws_connect(f"{_base(server)}/ws", headers=_headers(server)) as socket,
    ):
        await socket.receive_json(timeout=1)
        await send(socket)
        message = await socket.receive(timeout=1)
        assert message.type == aiohttp.WSMsgType.CLOSE
        assert socket.close_code in (1008, 1009)  # policy violation, or too big


@pytest.mark.asyncio
async def test_a_newer_phone_replaces_the_older_one(tmp_path):
    async with running_phone(tmp_path) as (server, http):
        url, headers = f"{_base(server)}/ws", _headers(server)
        async with http.ws_connect(url, headers=headers) as older:
            await older.receive_json(timeout=1)
            async with http.ws_connect(url, headers=headers) as newer:
                assert (await older.receive(timeout=1)).type == aiohttp.WSMsgType.CLOSE
                assert older.close_code == REPLACED_CLOSE_CODE
                assert await newer.receive_json(timeout=1) == {"type": "mic", "on": True}
