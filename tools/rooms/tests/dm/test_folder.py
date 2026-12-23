"""The direct message's folder: files cross it, and what is deleted while it is off stays."""

import shutil
import threading
from pathlib import Path

import pytest

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.workers import files, transfer
from signal_rooms.dm import set_folder
from signal_rooms.files.brake.judge import SETTLE_S
from signal_rooms.membership.join.host.create import create_room
from signal_rooms.store import get_room


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch):
    """These rounds send within milliseconds what the workers spread over minutes, which the
    per-peer rate limit would throttle."""
    monkeypatch.setattr("signal_rooms.sync.guard.RATE_PER_S", 1e9)


class Folder:
    """One person's side of a room or direct message: its workers, and a delete clock to move."""

    def __init__(self, world, name: str, room: str) -> None:
        node = world.cluster[name]
        state_dir = node.install.state_dir
        context = DaemonContext(
            node.install.identity, state_dir, None, lambda: node.install.link, True
        )
        context.add_component("sync", node.engine)
        context.add_component("room_content", node.engine.content)
        self.files = files.make(context)
        transfer.make(context)
        self.runner = context.component("transfer")
        entry = get_room(state_dir, room)
        self.path = Path(entry.files_folder if entry.dm else entry.folder)
        self.now = 0.0
        self.files.for_room(room).brake.clock = lambda: self.now

    def scan(self) -> None:
        self.files.tick_all()
        self.now += SETTLE_S + 1
        self.files.tick_all()


def _switch(world, room: str, on: bool, *names: str) -> None:
    for name in names:
        set_folder(world.deps(name), room, on)
        world.cluster.settle()


def _sync(world, a: Folder, b: Folder) -> None:
    for side in (a, b, a):
        side.scan()
        world.cluster.settle()
        for other in (a, b):
            other.runner.tick_all(threading.Event())


def test_a_delete_made_while_the_folder_is_off_stays_on_one_side(make_world):
    world = make_world()
    room = world.open("a", "b")
    world.open("b", "a")
    world.cluster.settle()
    _switch(world, room, True, "a", "b")
    for name in "ab":
        world.tick(name)
    a, b = Folder(world, "a", room), Folder(world, "b", room)
    assert a.path != b.path

    (a.path / "notes.txt").write_text("kept")
    _sync(world, a, b)
    assert (b.path / "notes.txt").read_text() == "kept"

    _switch(world, room, False, "a")
    (b.path / "notes.txt").unlink()
    _switch(world, room, True, "a", "b")
    b.scan()  # b looks first: with its old record this would post a delete
    world.cluster.settle()
    _sync(world, a, b)

    assert (a.path / "notes.txt").read_text() == "kept"
    assert (b.path / "notes.txt").read_text() == "kept"
    (a.path / "after.txt").write_text("new")
    _sync(world, a, b)
    assert (b.path / "after.txt").read_text() == "new"


def _turn(world, room: str, on: bool) -> None:
    """Shared files off (b does it, while a sleeps) or on again (a is back), in either kind of
    room: the direct message's folder switch, or an ordinary room's mode down and up."""
    log = world.cluster.log
    if room != world.cluster.room_id:
        _switch(world, room, on, *(("a", "b") if on else ("b",)))
        return
    log.set_mode("full_trust" if on else "chat_only")
    if on:
        log.opt_in(world.cluster["a"].signer, "full_trust")
        world.cluster.feed("a")
    world.cluster.feed("b")
    world.cluster.settle()


@pytest.mark.parametrize("b_scans_first", [False, True])
@pytest.mark.parametrize("kind", ["direct message", "ordinary room"])
def test_a_newer_edit_survives_off_and_on(make_world, kind, b_scans_first):
    world = make_world("ba")  # b owns the ordinary room, so it can lower the mode
    room = world.cluster.room_id
    if kind == "direct message":
        room = world.open("a", "b")
        world.open("b", "a")
        world.cluster.settle()
        _switch(world, room, True, "a", "b")
        for name in "ab":
            world.tick(name)
    a, b = Folder(world, "a", room), Folder(world, "b", room)
    (a.path / "notes.txt").write_text("v1")
    _sync(world, a, b)

    world.cluster.offline("a")  # a's PC sleeps
    (b.path / "notes.txt").write_text("v2, newer")
    b.scan()
    _turn(world, room, False)
    world.cluster.online("a")
    if room == world.cluster.room_id:
        world.cluster.feed("a")
    world.cluster.settle()
    for side in (a, b):
        side.scan()
    _turn(world, room, True)
    if b_scans_first:
        b.scan()
    a.scan()  # a's scan lands first
    world.cluster.settle()
    b.runner.tick_all(threading.Event())  # before b's next scan
    _sync(world, a, b)

    # It may have moved into a conflict copy, but it must still be somewhere.
    held = {p.read_text() for side in (a, b) for p in side.path.glob("notes*.txt")}
    assert "v2, newer" in held


def test_a_new_room_never_takes_a_direct_messages_folder(make_world):
    world = make_world()
    room = world.open("a", "b")
    world.open("b", "a")
    world.cluster.settle()
    _switch(world, room, True, "a", "b")
    world.tick("a")
    folder = Path(world.dms("a")[0]["files_folder"])
    shutil.rmtree(folder)  # the person deleted it; the direct message still points there
    made = create_room(world.deps("a"), folder.name, "full_trust")
    assert Path(made.folder) != folder
