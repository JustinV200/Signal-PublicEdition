"""The client against the door: a whole move, dropped links, bad files and impostors."""

import errno
import http.client
import json
import os
import threading
from contextlib import contextmanager
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from support.linked_pcs import SECRET, Files, NewPc
from support.stand_in_net import BETA, StandInNet

from signal_fleet.errors import LinkLost, OutOfSpace, PeerRefused
from signal_fleet.link import Client, Connection
from signal_fleet.link.connection import Call
from signal_fleet.link.door import open_door
from signal_fleet.move import Departure, OldInfo, PeerChoice, WasOn, depart

ME = OldInfo("alpha", "alpha-id", "win32", "abc123")


@pytest.fixture
def new():
    pc = NewPc()
    with open_door(pc.net, pc.door):
        yield pc


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "notes.txt").write_bytes(b"line one\r\nline two\n")
    (tmp_path / "big.bin").write_bytes(os.urandom(3 << 20))
    (tmp_path / "empty").write_bytes(b"")
    return tmp_path


def contents(folder) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_a_whole_move_over_the_link(new, folder):
    old = Files(new.world, folder)
    depart(old, new.client(old), PeerChoice("beta", "beta-id", ME))
    new.arriving.finish()
    assert new.inbox.files == contents(folder)
    assert new.inbox.secrets == [SECRET]
    assert new.world.b.identity and not new.world.a.identity


def test_files_survive_a_cut(new, folder):
    old = Files(new.world, folder)
    peer = new.client(old)
    peer.start(departure_for(new), ME)
    listing = old.collect()
    missing = peer.send_listing(listing)
    new.net.cut_after = 2 << 20
    assert peer.send_files(listing, missing) == []
    assert new.net.cut_after is None and new.net.connections == 2
    assert new.inbox.files == contents(folder)


def departure_for(new: NewPc):
    was_on = WasOn((), (), False, {})
    return Departure(1, "0a1b2c", "beta", "beta-id", "sending", True, was_on, "now")


def test_a_file_that_changed_and_a_full_disk_are_said(new, folder):
    old = Files(new.world, folder)
    peer = new.client(old)
    peer.start(departure_for(new), ME)
    listing = old.collect()
    peer.send_listing(listing)
    keys = {entry.rel: entry.key for entry in listing.entries}
    (folder / "notes.txt").write_bytes(b"short")
    (folder / "big.bin").unlink()
    assert sorted(peer.send_files(listing, list(keys.values()))) == sorted(
        [keys["notes.txt"], keys["big.bin"]]
    )
    assert set(new.inbox.files) == {"empty"}
    new.inbox.failure = OSError(errno.ENOSPC, "full")
    with pytest.raises(OutOfSpace, match="disk is full"):
        peer.send_files(listing, list(keys.values()))


@contextmanager
def impostor():
    """Something that answers like the door but doesn't know the code."""
    requests: list[tuple[str, bytes]] = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 5

        def do_GET(self):
            self._say({"protocol": 1, "nonce": "00", "name": "beta", "head": "", "platform": ""})

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            requests.append((self.path, body))
            self._say({"proof": "0" * 64})

        def _say(self, value):
            data = json.dumps(value).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}).start()
    try:
        yield server.server_address[1], requests
    finally:
        server.shutdown()
        server.server_close()


def test_reconnect_proves_the_server_again(folder):
    """Attack break 9: after a drop another listener answers; no secret or file leaves."""
    new = NewPc()
    old = Files(new.world, folder)
    with open_door(new.net, new.door):
        connection = new.connection()
        peer = Client(connection, old)
        peer.start(departure_for(new), ME)
        listing = old.collect()
        missing = peer.send_listing(listing)
    connection.close()
    with impostor() as (port, requests):
        new.net.port = port
        for send in (peer.send_secrets, lambda: peer.send_files(listing, missing)):
            with pytest.raises(PeerRefused, match="isn't beta"):
                send()
    assert [path for path, _ in requests] == ["/v1/pair", "/v1/pair"]
    assert not any(b"made-up-seed" in body for _, body in requests)


def test_a_link_that_stays_down_is_given_up_after_ten_minutes():
    now = [0.0]
    pauses = []

    def sleep(seconds):
        pauses.append(seconds)
        now[0] += seconds

    net = StandInNet()
    net.connect = lambda pc, timeout_s: Down("127.0.0.1", 1)
    connection = Connection(net, BETA, "AAAA", clock=lambda: now[0], sleep=sleep)
    with pytest.raises(LinkLost):
        connection.send(Call("/v1/release", lambda: b"{}", 2))
    assert pauses[:6] == [1, 2, 4, 8, 16, 30] and max(pauses) == 30
    assert 570 <= sum(pauses) <= 600


class Down(http.client.HTTPConnection):
    def connect(self):
        raise ConnectionRefusedError


def test_a_request_that_times_out_after_15_minutes_is_still_retried(new, folder, monkeypatch):
    old = Files(new.world, folder)
    now = [0.0]
    connection = Connection(
        new.net, BETA, new.gate.code, clock=lambda: now[0], sleep=lambda seconds: None
    )
    exchange = connection._exchange
    waited: list[float] = []

    def slow(call):
        waited.append(call.timeout_s)
        if len(waited) == 1:
            now[0] += call.timeout_s
            raise TimeoutError
        return exchange(call)

    monkeypatch.setattr(connection, "_exchange", slow)
    peer = Client(connection, old)
    peer.start(departure_for(new), ME)
    assert waited == [900, 900]
    listing = old.collect()
    peer.send_listing(listing)
    # The rules the fake PCs check need the old one to have saved "asked" by now.
    new.world.a.departure = replace(departure_for(new), phase="asked")
    peer.ready(listing.digest())
    peer.cancel("0a1b2c")
    assert waited[2:] == [60, 900, 900]


def test_the_vault_is_asked_once_for_the_same_logins(new, folder):
    old = Files(new.world, folder)
    logins = [b"made-up logins"]
    old.rooms_secret = lambda: None
    old.accounts_secret = lambda: logins[0]
    peer = new.client(old)
    peer.start(departure_for(new), ME)
    peer.send_secrets()
    peer.send_secrets()
    assert new.inbox.secrets == [b"made-up logins"]
    logins[0] = b"one more login"
    new.inbox.failure = OSError("the vault said no")
    for _ in range(2):  # a failure isn't remembered
        with pytest.raises(PeerRefused):
            peer.send_secrets()
    new.inbox.failure = None
    peer.send_secrets()
    peer.send_secrets()
    assert new.inbox.secrets == [b"made-up logins", *[b"one more login"] * 3]
