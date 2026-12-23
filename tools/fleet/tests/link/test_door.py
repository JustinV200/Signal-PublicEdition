"""The new PC's door: who gets past it, what it serves and what it takes to pair."""

import http.client
import json
import logging

import pytest
from support.linked_pcs import NewPc
from support.stand_in_net import LOGIN

from signal_fleet.errors import PeerRefused
from signal_fleet.link import ROUTES
from signal_fleet.link.door import open_door

GOOD = {"Host": "beta.tail.test:8480", "Tailscale-User-Login": LOGIN}


@pytest.fixture
def new():
    pc = NewPc()
    with open_door(pc.net, pc.door):
        yield pc


def ask(new: NewPc, method: str, path: str, headers: dict, body: bytes | None = None):
    link = http.client.HTTPConnection("127.0.0.1", new.net.port, timeout=10)
    link.putrequest(method, path, skip_host=True)
    for name, value in headers.items():
        link.putheader(name, value)
    if body is not None and "Content-Length" not in headers:
        link.putheader("Content-Length", str(len(body)))
    link.endheaders(body)
    response = link.getresponse()
    response.read()
    link.close()
    return response


def without(name: str) -> dict:
    return {key: value for key, value in GOOD.items() if key != name}


REFUSED = [
    ("wrong host", "GET", "/v1/hello", {**GOOD, "Host": "127.0.0.1:8480"}),
    ("no host", "GET", "/v1/hello", without("Host")),
    ("wrong login", "GET", "/v1/hello", {**GOOD, "Tailscale-User-Login": "other@example.com"}),
    ("no login", "GET", "/v1/hello", without("Tailscale-User-Login")),
    ("an origin", "GET", "/v1/hello", {**GOOD, "Origin": "https://beta.tail.test:8480"}),
    ("unknown route", "GET", "/v1/files", GOOD),
    ("unknown method", "PUT", "/v1/hello", GOOD),
    ("no session", "POST", "/v1/start", GOOD),
    ("wrong session", "POST", "/v1/start", {**GOOD, "X-Fleet-Session": "0" * 64}),
    ("oversized body", "POST", "/v1/pair", {**GOOD, "Content-Length": str(2 << 20)}),
]


@pytest.mark.parametrize(
    ("what", "method", "path", "headers"), REFUSED, ids=[r[0] for r in REFUSED]
)
def test_door_refuses(new, what, method, path, headers):
    response = ask(new, method, path, headers)
    assert response.status in (403, 404, 413, 501)
    assert response.will_close
    assert new.world.b.arrival is None


def test_routes_are_pinned(new):
    by_hand = {
        ("GET", "/v1/hello"),
        ("POST", "/v1/pair"),
        ("POST", "/v1/start"),
        ("POST", "/v1/listing"),
        ("POST", "/v1/files"),
        ("POST", "/v1/bundle"),
        ("POST", "/v1/secret/rooms"),
        ("POST", "/v1/secret/accounts"),
        ("POST", "/v1/ready"),
        ("POST", "/v1/release"),
        ("POST", "/v1/cancel"),
    }
    assert by_hand == ROUTES
    served = {("POST", path) for path in new.door.routes.handlers}
    assert served | {("GET", "/v1/hello"), ("POST", "/v1/pair")} == ROUTES


def test_pairing_takes_the_code_and_five_misses_change_it(new):
    first = new.gate.code
    typed = f" {first.lower().replace('-', ' ')} "
    assert new.connection(typed).open()["head"] == "abc123"
    for _ in range(5):
        assert new.gate.code == first
        with pytest.raises(PeerRefused, match="type the new code"):
            new.connection("AAAA-AAAA-AAAA-AAAA").open()
    assert new.gate.code != first
    assert new.codes == [first, new.gate.code]


def test_the_log_holds_no_code_or_session(new, caplog):
    caplog.set_level(logging.INFO)
    link = new.connection()
    link.open()
    ask(new, "GET", "/v1/secret-in-the-path", GOOD)
    link.close()
    assert "POST /v1/pair 200" in caplog.text and "(unknown) 404" in caplog.text
    for secret in (new.gate.code, "secret-in-the-path", link._session, json.dumps(GOOD)):
        assert secret not in caplog.text
