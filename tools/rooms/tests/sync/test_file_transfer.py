"""File transfer between engines on a fake network: an edit reaches a member, even via a third."""

import os
import threading
from pathlib import Path

import pytest

from signal_rooms.files import FileSync, SyncState
from signal_rooms.files.transfer import TransferRunner, chunk_registration
from signal_rooms.files.transfer import fetch as fetch_module
from signal_rooms.wire import loads_strict

STOP = threading.Event()
TEXT = os.urandom(700_000)  # two chunks


@pytest.fixture(autouse=True)
def no_pacing(monkeypatch):
    monkeypatch.setattr(fetch_module, "PACE_S", 0)


class Member:
    """One node's file side: its FileSync and transfer runner over the node's room folder."""

    def __init__(self, node, room_id: str) -> None:
        self.engine, self.room_id = node.engine, room_id
        self.folder = Path(node.room.folder)
        state = SyncState(node.install.state_dir / "rooms" / room_id / "files.json")
        self.sync = FileSync(room_id, self.folder, state, admission=lambda: "us")
        self.runner = TransferRunner(node.install.state_dir, lambda room: self.sync, node.engine)
        node.engine.register("chunk", chunk_registration(self.runner.index))

    def write(self, name: str, data: bytes) -> None:
        (self.folder / name).write_bytes(data)
        self.sync.tick(self.engine.content)  # posts the new version
        self.runner.tick_all(STOP)  # refreshes what we serve

    def catch_up(self) -> None:
        self.runner.tick_all(STOP)  # fetch and place
        self.runner.tick_all(STOP)  # refresh what we serve


def test_edit_reaches_member(make_cluster):
    cluster = make_cluster("ab")
    cluster.open_doors()
    a, b = (Member(cluster[n], cluster.room_id) for n in "ab")
    a.write("notes.bin", TEXT)
    cluster.tick("b")  # B pulls the new version item
    b.catch_up()
    assert (b.folder / "notes.bin").read_bytes() == TEXT
    assert b.sync.tick(b.engine.content) == []  # the placed file isn't an edit


def test_gets_it_via_third(make_cluster):
    cluster = make_cluster("abc")
    cluster.open_doors()
    a, b, c = (Member(cluster[n], cluster.room_id) for n in "abc")
    cluster.offline("b")
    a.write("notes.bin", TEXT)
    cluster.tick("c")
    c.catch_up()
    assert (c.folder / "notes.bin").read_bytes() == TEXT
    cluster.offline("a")
    cluster.online("b")
    cluster.tick("b")  # B pulls the version item from C (A is gone)
    b.catch_up()
    assert (b.folder / "notes.bin").read_bytes() == TEXT


def test_a_member_who_has_not_opted_in_is_never_asked(make_cluster):
    """Regression: each refusal counted against us, until they blocked us for a day."""

    def modes(log, signers):
        log.set_mode("full_trust")  # up: each member must opt in
        log.opt_in(signers["b"], "full_trust")

    cluster = make_cluster("abc", mode="read_only_agent", prepare=modes)
    cluster.open_doors()
    a, b = (Member(cluster[n], cluster.room_id) for n in "ab")
    for n in range(12):
        (a.folder / f"{n}.txt").write_bytes(f"file {n}".encode())
    a.sync.tick(a.engine.content)
    cluster.tick("b")
    cluster.offline("a")  # only C is left to ask

    link, asked = cluster["b"].install.link, []
    send = link.send

    def recording(node, frame, **kwargs):
        asked.append((node, loads_strict(frame)["t"]))
        return send(node, frame, **kwargs)

    link.send = recording
    for _ in range(3):
        b.runner.tick_all(STOP)
    assert b.sync.manifest(b.engine.content)  # B does want them
    assert (cluster["c"].install.link.node_id, "chunk") not in asked
