"""The web trigger's URL security table: https to public addresses only, on every hop, with
the address actually connected to checked (DNS rebinding) and size capped. No real
network: the resolver and the request are fakes."""

import socket
import threading
import time
from datetime import datetime

import pytest

from signal_scheduler.checks import CheckContext
from signal_scheduler.triggers.world.web import WebRefused, fetch_page
from signal_scheduler.triggers.world.web.fetch import MAX_PAGE_BYTES, Target
from signal_scheduler.triggers.world.web.https import _PinnedHttps, request
from signal_scheduler.validate import validate_trigger

PUBLIC_IP = "93.184.215.14"
HOME = "https://example.com/"


def _redirect(location: str) -> dict:
    return {"status": 302, "location": location}


# (url, pages by host/path as {status, location, body}, names -> addresses, the peer the
#  socket really reached (None: the checked address), words in the refusal or None)
CASES = {
    "http-scheme": ("http://example.com/", {}, {}, None, "Only https"),
    "loopback-literal": ("https://127.0.0.1/", {}, {}, None, "private or local"),
    "private-literal": ("https://10.0.0.5/", {}, {}, None, "private or local"),
    "ipv6-loopback": ("https://[::1]/", {}, {}, None, "private or local"),
    "ipv4-mapped-private": ("https://[::ffff:192.168.1.1]/", {}, {}, None, "private or local"),
    "localhost-name": ("https://localhost/", {}, {}, None, "Local names"),
    "short-loopback": ("https://127.1/", {}, {}, None, "private or local"),
    "hex-loopback": ("https://0x7f000001/", {}, {}, None, "private or local"),
    "localhost-dot": ("https://localhost./", {}, {}, None, "Local names"),
    "zone-id": ("https://[fe80::1%25eth0]/", {}, {}, None, "private or local"),
    "user-info": ("https://me@example.com/", {}, {}, None, "user name"),
    "other-port": ("https://example.com:8443/", {}, {}, None, "standard https port"),
    "name-resolves-private": (HOME, {}, {"example.com": ["10.1.2.3"]}, None, "resolves to"),
    "name-resolves-to-one-loopback": (
        HOME,
        {},
        {"example.com": [PUBLIC_IP, "127.0.0.1"]},
        None,
        "resolves to",
    ),
    "name-resolves-link-local": (
        HOME,
        {},
        {"example.com": ["169.254.169.254"]},
        None,
        "resolves to",
    ),
    "name-resolves-multicast": (HOME, {}, {"example.com": ["224.0.0.1"]}, None, "resolves to"),
    "redirect-to-private-literal": (
        HOME,
        {"example.com/": _redirect("https://192.168.0.1/admin")},
        {},
        None,
        "private or local",
    ),
    "redirect-to-private-name": (
        HOME,
        {"example.com/": _redirect("https://inner.test/")},
        {"inner.test": ["10.0.0.1"]},
        None,
        "resolves to",
    ),
    "redirect-to-http": (
        HOME,
        {"example.com/": _redirect("http://example.com/")},
        {},
        None,
        "Only https",
    ),
    "too-many-redirects": (HOME, {"example.com/": _redirect("/")}, {}, None, "more than 5"),
    "rebinding-peer-differs": (HOME, {"example.com/": {}}, {}, "10.0.0.9", "different address"),
    "oversize-body": (
        HOME,
        {"example.com/": {"body": "x" * (MAX_PAGE_BYTES + 1)}},
        {},
        None,
        "over",
    ),
    "public-page-passes": (
        HOME,
        {"example.com/": _redirect("/home"), "example.com/home": {}},
        {},
        None,
        None,
    ),
}


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_web_url_security(case, make_net, make_page) -> None:
    url, raw_pages, names, peer, refusal = case
    pages = {key: make_page(**{"body": "<p>hi</p>", **spec}) for key, spec in raw_pages.items()}
    net, requests = make_net(pages, names, peer)
    if refusal is None:
        final_url, response = fetch_page(url, net)
        assert (final_url, response.status) == ("https://example.com/home", 200)
        assert {(r.host, r.address) for r in requests} == {("example.com", PUBLIC_IP)}
        return
    with pytest.raises(WebRefused, match=refusal):
        fetch_page(url, net)
    # Every request that went out went to a public, checked address.
    assert all(request.address == PUBLIC_IP for request in requests)


@pytest.mark.parametrize(
    "url", ["http://example.com/", "https://127.0.0.1/", "https://[fe80::1]/", "https://localhost/"]
)
def test_a_refused_url_fails_validation(url) -> None:
    trigger = {"kind": "web", "url": url}
    errors = validate_trigger(trigger, CheckContext(now=datetime.now().astimezone()))
    assert set(errors) == {"trigger.url"}


def test_the_fetch_deadline_holds_against_a_slow_drip() -> None:
    """A server that dribbles bytes can't hold the fetch past its wall-clock deadline
    (the TLS handshake never completes). Loopback only."""
    server = socket.create_server(("127.0.0.1", 0))
    stop = threading.Event()

    def drip() -> None:
        conn, _ = server.accept()
        while not stop.wait(0.1):
            try:
                conn.send(b"\x00")
            except OSError:
                return

    threading.Thread(target=drip, daemon=True).start()
    port = server.getsockname()[1]
    start = time.monotonic()
    target = Target("example.com", "127.0.0.1", port, "/", start + 0.5, 1000)
    try:
        with pytest.raises(WebRefused, match="too long"):
            request(target)
    finally:
        stop.set()
        server.close()
    assert time.monotonic() - start < 3


def test_abort_shuts_the_tls_socket_once_wrapped(monkeypatch) -> None:
    """wrap_socket detaches the raw socket, so abort() must cut the wrapped one."""
    calls: list = []

    class FakeTls:
        def shutdown(self, how) -> None:
            calls.append(("shutdown", how))

        def close(self) -> None:
            calls.append(("close",))

    server = socket.create_server(("127.0.0.1", 0))
    conn = _PinnedHttps(Target("example.com", "127.0.0.1", server.getsockname()[1], "/", 0, 1), 5)
    monkeypatch.setattr(conn._context, "wrap_socket", lambda raw, server_hostname: FakeTls())
    try:
        conn.connect()
        conn.abort()
    finally:
        if conn.raw is not None:
            conn.raw.close()
        server.close()
    assert calls == [("shutdown", socket.SHUT_RDWR)]


def test_a_socket_timeout_reports_too_long(monkeypatch) -> None:
    """A socket timeout before the deadline reads as too slow, not a fetch failure."""

    def fake(self) -> None:
        raise TimeoutError("timed out")

    monkeypatch.setattr(_PinnedHttps, "connect", fake)
    target = Target("example.com", "127.0.0.1", 443, "/", time.monotonic() + 60, 1000)
    with pytest.raises(WebRefused, match="too long"):
        request(target)
