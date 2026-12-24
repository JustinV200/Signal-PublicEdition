"""The phone door's connections: errors close them, normal replies keep them."""

import asyncio
import contextlib

from signal_console.server.remote import IDENTITY_HEADER

from .conftest import HOST, LOGIN, ORIGIN


async def _raw_exchange(
    phone, first_request: str, next_request: str, first_end: bytes
) -> tuple[bytes, bytes]:
    """Send raw requests on one connection; the first reply up to `first_end`, then the rest."""
    reader, writer = await asyncio.open_connection("127.0.0.1", phone.client.port)
    writer.write(first_request.encode())
    first = await asyncio.wait_for(reader.readuntil(first_end), timeout=2)
    writer.write(next_request.encode())
    rest = b""
    with contextlib.suppress(ConnectionError):  # writing to a closed connection can reset it
        rest = await asyncio.wait_for(reader.read(4096), timeout=2)
    writer.close()
    return first, rest


def _served(extra: str = "") -> str:
    return f"Host: {HOST}:8443\r\n{extra}"


async def test_a_refused_requests_trailer_cannot_log_in_the_next_one(phone):
    # aiohttp answers an unknown Expect with a 417 before the guard runs, and its parser
    # adds a chunked request's trailers to the next request's headers on the connection.
    smuggle = (
        f"GET /api/state HTTP/1.1\r\n{_served()}Expect: zzz\r\n"
        f"Transfer-Encoding: chunked\r\n\r\n0\r\n{IDENTITY_HEADER}: {LOGIN}\r\n\r\n"
    )
    page = f"GET / HTTP/1.1\r\n{_served()}\r\n"
    first, second = await _raw_exchange(phone, smuggle, page, first_end=b"Unknown Expect: zzz")
    assert first.startswith(b"HTTP/1.1 417")
    assert b"Connection: close" in first
    assert second == b""  # closed, so the page was never served


async def test_an_error_closes_the_connection_and_a_normal_reply_keeps_it(phone):
    login = f"{IDENTITY_HEADER}: {LOGIN}\r\n"
    ok = f"GET /mobile.html HTTP/1.1\r\n{_served(login)}\r\n"
    # A 405 from the router skips the guard's refuse(), so only the hook closes it.
    extra = f"{login}Origin: {ORIGIN}\r\nContent-Length: 0\r\n"
    wrong = f"PUT / HTTP/1.1\r\n{_served(extra)}\r\n"
    first, second = await _raw_exchange(phone, ok, ok, first_end=b"</p>")
    assert first.startswith(b"HTTP/1.1 200")
    assert b"Connection: close" not in first
    assert second.startswith(b"HTTP/1.1 200")  # the same connection served again
    first, second = await _raw_exchange(phone, wrong, ok, first_end=b"405: Method Not Allowed")
    assert first.startswith(b"HTTP/1.1 405")
    assert b"Connection: close" in first
    assert second == b""


async def test_a_doubled_login_header_is_refused(phone):
    doubled = f"{IDENTITY_HEADER}: {LOGIN}\r\n{IDENTITY_HEADER}: {LOGIN}\r\n"
    response = await phone.client.get(
        "/mobile.html", headers=[("Host", f"{HOST}:8443"), *_pairs(doubled)]
    )
    assert response.status == 403


def _pairs(text: str) -> list[tuple[str, str]]:
    return [tuple(line.split(": ", 1)) for line in text.strip().split("\r\n")]  # type: ignore[misc]


async def test_a_refused_path_is_logged_cut_and_escaped(phone, caplog):
    headers = {**phone.headers(), IDENTITY_HEADER: "someone@example.com"}
    response = await phone.client.get("/%0a%0dINJECT", headers=headers)
    assert response.status == 403
    assert "INJECT" in caplog.text
    assert "\rINJECT" not in caplog.text
