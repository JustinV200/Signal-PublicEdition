"""The security table, part 3: what changes while a share runs, and git trouble."""

import os
import threading
from pathlib import Path

import pytest
from fakes.files_room import make_dir_link

from signal_rooms.code.git import GitError
from signal_rooms.code.share import ShareError
from signal_rooms.code.share import place as place_module
from signal_rooms.code.share import source as source_module

from .conftest import put_file, room_files

SAVE_WAIT_S = 10


def _swap_file(world, path):
    other = world.tmp / "other"
    other.write_text("not what was judged")
    os.replace(other, path)


def _swap_parent(world, path):
    elsewhere = world.tmp / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / path.name).write_text("not what was judged")
    path.parent.rename(world.tmp / "moved")
    make_dir_link(elsewhere, path.parent)


def _swap_parent_same_file(world, path):
    moved = world.tmp / "moved"
    path.parent.rename(moved)
    make_dir_link(moved, path.parent)


@pytest.mark.parametrize("swap", [_swap_file, _swap_parent, _swap_parent_same_file])
def test_swapped_between_check_and_open(world, monkeypatch, swap):
    path = put_file(world, "sub/s.txt")
    real_open = os.open

    def swap_then_open(target, *args, **kwargs):
        if Path(target) == path:
            monkeypatch.setattr(os, "open", real_open)
            swap(world, path)
        return real_open(target, *args, **kwargs)

    monkeypatch.setattr(os, "open", swap_then_open)
    with pytest.raises(ShareError, match="changed"):
        world.share(path)
    assert room_files(world) == {}


def _setting(value):
    def change(world):
        # As the route does it, while the share holds its lock: it must not wait for the share.
        saving = threading.Thread(
            target=world.service.setting, args=(world.room, value), daemon=True
        )
        saving.start()
        saving.join(SAVE_WAIT_S)
        assert not saving.is_alive(), "the setting waited for the running share"

    return change


@pytest.mark.parametrize(
    "change",
    [
        lambda world: world.rules(exclude=["app.py"]),
        lambda world: world.unlink(),
        _setting("ask"),
        _setting("off"),
    ],
    ids=["excluded", "unlinked", "ask", "off"],
)
def test_changed_right_before_the_gate(world, monkeypatch, change):
    real_gate = place_module._gate

    def change_then_gate(*args):
        change(world)
        real_gate(*args)

    monkeypatch.setattr(place_module, "_gate", change_then_gate)
    with pytest.raises(ShareError):
        world.share(world.clone.path / "app.py")
    assert room_files(world) == {}


@pytest.mark.parametrize("error", ["git exited with 128", "git took longer than 15 s"])
def test_git_trouble_refuses(world, monkeypatch, error):
    def fail(*args, **kwargs):
        raise GitError(error)

    monkeypatch.setattr(source_module, "run_git", fail)
    with pytest.raises(ShareError, match="git"):
        world.share(world.clone.path / "app.py")
    assert room_files(world) == {}
