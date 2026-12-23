"""Leaving a room: keep or delete the local copy, and never delete outside the rooms home."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from signal_rooms.membership.admin import (
    AdminError,
    delete_copy_files,
    leave_room,
    reconcile_all,
)
from signal_rooms.store import get_room

ROOM = "cd" * 32


def _make_link(link: Path, target: Path) -> None:
    """A directory symlink, or a junction on Windows without symlink rights; else skip."""
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        made = (
            sys.platform == "win32"
            and subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True
            ).returncode
            == 0
        )
        if not made:
            pytest.skip("this OS refuses to make links here")


@pytest.mark.parametrize("delete", [False, True])
def test_leave_keeps_or_deletes_copy(make_cluster, deps, delete):
    cluster = make_cluster("abc")
    cluster.settle()
    cluster.post("c", "before leaving")
    folder = Path(get_room(cluster["c"].install.state_dir, cluster.room_id).folder)
    (folder / "note.txt").write_text("mine")
    result = leave_room(deps(cluster, "c"), cluster.room_id, delete_copy=delete)
    assert result["deleted"] is delete and result["also"] == []
    assert get_room(cluster["c"].install.state_dir, cluster.room_id).status == "removed"
    assert (folder / "note.txt").exists() is not delete
    assert (folder / "log" / "items").exists() is not delete
    assert list((folder / "log").glob("*.json"))  # the log stays either way
    cluster.settle()
    assert cluster["c"].signer.pub not in cluster["a"].room.view.current().members


@pytest.mark.parametrize("moved", ["before signing", "after signing"])
def test_leave_never_deletes_another_rooms_folder(make_cluster, deps, monkeypatch, moved):
    cluster = make_cluster("abc")
    cluster.settle()
    c = deps(cluster, "c")
    folder = Path(get_room(c.state_dir, cluster.room_id).folder)
    entries = len(cluster["c"].room.log.hashes())

    def swap(*args, **changes):
        folder.rename(folder.with_name("moved away"))
        (folder / "log").mkdir(parents=True)
        (folder / "log" / f"{'ab' * 32}.json").write_text("{}")
        (folder / "other.txt").write_text("another room's file")

    if moved == "before signing":
        swap()
    else:  # update_room runs between the signature and the delete
        monkeypatch.setattr("signal_rooms.membership.admin.sign.leave.update_room", swap)
    with pytest.raises(AdminError, match="nothing was deleted") as refusal:
        leave_room(c, cluster.room_id, delete_copy=True)
    signed = moved == "after signing"
    assert ("You left the room" in str(refusal.value)) is signed
    assert len(cluster["c"].room.log.hashes()) == entries + signed
    assert (folder / "other.txt").exists() and (folder.with_name("moved away") / "log").exists()


def _room_folder(home: Path) -> Path:
    """A folder in `home` that holds the create entry of the room ROOM."""
    folder = home / "room"
    log = folder / ("Log" if sys.platform == "win32" else "log")  # one name to Windows
    log.mkdir(parents=True)
    (log / f"{ROOM}.json").write_text("{}")
    return folder


@pytest.mark.parametrize("by", ["another room", "a link", "a link one level down"])
@pytest.mark.parametrize("last", ["sub/one.txt", "items/i.json"])
def test_delete_stops_when_the_folder_is_swapped_partway(tmp_path, monkeypatch, by, last):
    """Once `last` is deleted another room's folder, or a link to it, takes the room's place; or a
    link to a folder of the other room takes the place of the folder `last` was in."""
    home = tmp_path / "home"
    folder, other = _room_folder(home), home / "other"
    names = ("sub/one.txt", "sub/two.txt", "log/items/i.json", "log/items/j.json")
    for name in names:
        for root in (folder, other):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text("x")
    (other / "log" / f"{'ab' * 32}.json").write_text("{}")
    real_unlink, swapped, real_iterdir = os.unlink, [], Path.iterdir
    # In name order, so `last` has a neighbour still to delete when the swap happens (Linux
    # lists in any order).
    monkeypatch.setattr(Path, "iterdir", lambda self: iter(sorted(real_iterdir(self))))

    def unlink(path, *args, **kwargs):
        real_unlink(path, *args, **kwargs)
        if not swapped and Path(path).as_posix().endswith(last):
            swapped.append(path)
            place = Path(path).parent if by == "a link one level down" else folder
            new = other / place.relative_to(folder)
            place.rename(home / "moved away")
            new.rename(place) if by == "another room" else _make_link(place, new)

    monkeypatch.setattr(os, "unlink", unlink)
    with pytest.raises(AdminError, match="so it stopped. Not deleted: ") as stopped:
        delete_copy_files(folder, home, ROOM)
    assert swapped and str(tmp_path) not in str(stopped.value)
    kept = folder if by == "another room" else other
    assert all((kept / name).exists() for name in names)


@pytest.mark.parametrize("swapped", ["before the chmod", "after the chmod"])
def test_retry_of_a_read_only_file_notices_a_swap(tmp_path, monkeypatch, swapped):
    """A read-only file fails to delete; around its retry a link takes its folder's place."""
    home, outside = tmp_path / "home", tmp_path / "outside"
    sub, kept = _room_folder(home) / "sub", outside / "note.txt"
    for path in (sub / "note.txt", kept):
        path.parent.mkdir()
        path.write_text("x")
    is_before = swapped == "before the chmod"
    kept.chmod(0o444 if is_before else 0o666)
    mode, real_chmod, real_unlink, calls = kept.stat().st_mode, os.chmod, os.unlink, []

    def swap():
        sub.rename(tmp_path / "moved away")
        _make_link(sub, outside)

    def unlink(path, *args, **kwargs):
        calls.append(path)
        if len(calls) > 1:
            return real_unlink(path, *args, **kwargs)
        if is_before:
            swap()
        raise PermissionError("read-only")

    def chmod(path, *args, **kwargs):
        real_chmod(path, *args, **kwargs)
        if not is_before:
            swap()

    monkeypatch.setattr(os, "unlink", unlink)
    monkeypatch.setattr(os, "chmod", chmod)
    with pytest.raises(AdminError, match="so it stopped"):
        delete_copy_files(home / "room", home, ROOM)
    assert kept.stat().st_mode == mode


def test_delete_copy_never_leaves_rooms_home(tmp_path):
    home = tmp_path / "home"
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "keep.txt").write_text("x")
    with pytest.raises(AdminError):
        delete_copy_files(outside, home, ROOM)
    assert (outside / "keep.txt").exists()
    # A link inside a room folder is unlinked, its target is never touched.
    folder, target = _room_folder(home), tmp_path / "target"
    target.mkdir()
    (target / "precious.txt").write_text("x")
    _make_link(folder / "shortcut", target)
    delete_copy_files(folder, home, ROOM)
    assert not (folder / "shortcut").exists() and (target / "precious.txt").exists()


def test_leave_reports_files_it_could_not_delete(make_cluster, deps, monkeypatch):
    cluster = make_cluster("abc")
    cluster.settle()

    real_unlink = os.unlink

    def in_use(path, *args, **kwargs):
        if Path(path).name == "open.txt":
            raise PermissionError("in use")
        real_unlink(path, *args, **kwargs)

    folder = Path(get_room(cluster["c"].install.state_dir, cluster.room_id).folder)
    for name in ("a.txt", "open.txt", "z.txt"):
        (folder / name).write_text("x")
    monkeypatch.setattr(os, "unlink", in_use)
    with pytest.raises(
        AdminError, match="You left the room, but some files couldn't be deleted: open.txt$"
    ):
        leave_room(deps(cluster, "c"), cluster.room_id, delete_copy=True)
    assert get_room(cluster["c"].install.state_dir, cluster.room_id).status == "removed"
    assert sorted(p.name for p in folder.iterdir()) == ["log", "open.txt"]


def test_leave_completes_when_the_index_cannot_be_written(make_cluster, deps, monkeypatch):
    cluster = make_cluster("abc")
    cluster.settle()
    c, state_dir = deps(cluster, "c"), cluster["c"].install.state_dir
    folder = Path(get_room(state_dir, cluster.room_id).folder)
    (folder / "note.txt").write_text("mine")

    def refuse(*args, **changes):
        raise PermissionError("in use")

    monkeypatch.setattr("signal_rooms.membership.admin.sign.leave.update_room", refuse)
    assert leave_room(c, cluster.room_id, delete_copy=True)["deleted"]
    assert not (folder / "note.txt").exists()
    reconcile_all(c)  # the admin worker's next tick catches the status up
    assert get_room(state_dir, cluster.room_id).status == "removed"


def test_delete_copy_survives_vanishing_and_read_only_files(tmp_path, monkeypatch):
    home = tmp_path / "home"
    folder = _room_folder(home)
    (folder / "sub").mkdir()
    for name in ("a.txt", "b.txt", "sub/x1.txt", "sub/x2.txt", "sub/x3.txt"):
        (folder / name).write_text("x")
    for name in ("b.txt", "sub/x3.txt"):  # as Git's objects are
        (folder / name).chmod(0o444)
    real_unlink = os.unlink

    def vanishing(path, *args, **kwargs):
        if Path(path).name in ("a.txt", "x1.txt", "x2.txt"):  # gone just before we remove it
            real_unlink(path, *args, **kwargs)
            raise FileNotFoundError(path)
        real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(os, "unlink", vanishing)
    assert delete_copy_files(folder, home, ROOM) == []
    assert [p.name.casefold() for p in folder.iterdir()] == ["log"]
