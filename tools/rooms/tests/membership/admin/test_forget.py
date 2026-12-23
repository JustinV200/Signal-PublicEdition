"""Forgetting a room: refused while it is ours, and afterwards gone from this PC only."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from fakes.join_cluster import JoinCluster
from fakes.join_steps import approve, confirm, new_room, pair

from signal_rooms.daemon.api.route_types import CONSOLE_ONLY
from signal_rooms.daemon.api.routes import admin as admin_routes
from signal_rooms.daemon.workers.files import FilesWorker
from signal_rooms.files import FILE_VERSION
from signal_rooms.membership.admin import (
    AdminDeps,
    AdminError,
    end_room,
    forget_room,
    kick,
    leave_room,
    reconcile_all,
)
from signal_rooms.membership.join import advance, make_code
from signal_rooms.paths import room_state_dir
from signal_rooms.store import get_room
from signal_rooms.sync.rooms import RoomSet


@pytest.fixture
def cluster(tmp_path):
    made = JoinCluster(tmp_path, "ab")
    yield made
    made.close()


def _deps(cluster, name: str) -> AdminDeps:
    node = cluster[name]
    return AdminDeps(
        node.install.identity, node.install.state_dir, node.deps.rooms_home, node.engine
    )


def _files(cluster, name: str) -> FilesWorker:
    node = cluster[name]
    components = {"sync": node.engine, "room_content": node.engine.content}
    return FilesWorker(SimpleNamespace(state_dir=node.install.state_dir, components=components))


def _join(cluster, room: str, code: str) -> Path:
    """b joins a's room; returns b's folder."""
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    advance(cluster["b"].deps, room)
    cluster.settle()
    return Path(get_room(cluster["b"].install.state_dir, room).folder)


def _shared(cluster, name: str, room: str) -> int:
    """How many file versions and log entries `name` holds."""
    content = cluster[name].engine.content
    log = cluster[name].engine.rooms.get(room).log.hashes()
    return len(content.accepted(room, FILE_VERSION)) + len(log)


def test_refused_while_still_a_member(cluster):
    room, code = new_room(cluster)
    folder = _join(cluster, room, code)
    (folder / "note.txt").write_text("mine")
    b = _deps(cluster, "b")
    with pytest.raises(AdminError, match="Leave it first"):
        forget_room(b, room, delete_copy=True)
    assert get_room(b.state_dir, room).status == "member"
    assert (folder / "note.txt").exists() and room_state_dir(b.state_dir, room).is_dir()


@pytest.mark.parametrize("how", ["kicked", "left", "ended"])
def test_forgotten_with_nothing_posted(cluster, how):
    room, code = new_room(cluster)
    folder = _join(cluster, room, code)
    b, files = _deps(cluster, "b"), _files(cluster, "b")
    (folder / "note.txt").write_text("mine")
    files.tick_all()  # the scanner knows the file, so a delete of it could be posted
    cluster.settle()
    if how == "kicked":
        kick(_deps(cluster, "a"), room, cluster["b"].key)
    elif how == "left":
        leave_room(b, room, delete_copy=False)
    else:
        end_room(_deps(cluster, "a"), room)
    cluster.settle()
    reconcile_all(b)
    before = _shared(cluster, "a", room)

    def release(room_id):
        files.tick_all()  # off the list, files still there
        files.forget_room(room_id)

    assert forget_room(b, room, True, release) == {"forgotten": True, "left": []}
    files.tick_all()
    cluster.settle()
    assert get_room(b.state_dir, room) is None and b.engine.rooms.get(room) is None
    assert not room_state_dir(b.state_dir, room).exists()
    assert [p.name for p in folder.iterdir()] == ["log"]
    assert _shared(cluster, "a", room) == before


def test_missing_folder_can_be_forgotten(cluster):
    room, code = new_room(cluster)
    folder = _join(cluster, room, code)
    b = _deps(cluster, "b")
    folder.rename(folder.with_name("moved"))
    b.engine.rooms = RoomSet(b.state_dir, cluster["b"].key)  # the next start
    b.engine.rooms.reload()
    assert forget_room(b, room, delete_copy=True)["left"] == []
    assert get_room(b.state_dir, room) is None
    assert folder.with_name("moved").exists()


def test_a_locked_file_is_named_and_the_room_is_still_gone(cluster, monkeypatch):
    room, code = new_room(cluster)
    folder = _join(cluster, room, code)
    b = _deps(cluster, "b")
    leave_room(b, room, delete_copy=False)
    (folder / "open.txt").write_text("x")
    real_unlink = os.unlink

    def in_use(path, *args, **kwargs):
        if Path(path).name == "open.txt":
            raise PermissionError("in use")
        real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(os, "unlink", in_use)
    assert forget_room(b, room, delete_copy=True) == {"forgotten": True, "left": ["open.txt"]}
    assert get_room(b.state_dir, room) is None


def test_invited_again_after_forgetting_joins(cluster):
    room, code = new_room(cluster)
    old = _join(cluster, room, code)
    b, files = _deps(cluster, "b"), _files(cluster, "b")
    files.tick_all()
    leave_room(b, room, delete_copy=False)
    cluster.settle()
    forget_room(b, room, False, files.forget_room)
    new = _join(cluster, room, make_code(cluster["a"].deps, room)["code"])
    assert new != old and get_room(b.state_dir, room).status == "member"
    (new / "again.txt").write_text("hello")
    files.tick_all()
    cluster.settle()
    posted = cluster["a"].engine.content.accepted(room, FILE_VERSION)
    assert [fields["path"] for _, fields in posted] == ["again.txt"]


def test_forget_is_console_only():
    routes = {route.path: route for route in admin_routes.ROUTES}
    assert routes["/admin/forget"].callers == CONSOLE_ONLY
