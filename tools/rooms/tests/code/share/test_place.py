"""Placing a share: signed and labelled, never over a file, nothing left when the post fails."""

import hashlib

import pytest

from signal_rooms.code.share import ShareError
from signal_rooms.code.share.model import Share
from signal_rooms.code.share.place import place
from signal_rooms.content import ItemError

from .conftest import room_files


def test_the_version_names_the_agent_and_the_scanner_adds_nothing(world):
    reply = world.share(world.clone.path / "app.py", agent="builder")
    ((record, fields),) = world.content.accepted(world.room, "file_version")
    assert record.hash == reply["version"]
    assert (fields["by"], fields["agent"], fields["path"]) == ("agent", "builder", reply["path"])
    assert world.sync.tick(world.content) == []


def test_a_refused_post_leaves_no_file(world, monkeypatch):
    def refuse(*args):
        raise ItemError("no")

    monkeypatch.setattr(world.content, "post", refuse)
    with pytest.raises(ShareError):
        world.share(world.clone.path / "app.py")
    assert room_files(world) == {}


def test_an_existing_file_at_the_target_survives(world):
    data = world.tmp / "frozen"
    data.write_bytes(b"new")
    sha256 = hashlib.sha256(b"new").hexdigest()
    share = Share("0" * 32, "app-0.py", "app.py", world.repo.id, "main", "a", 3, sha256, 0)
    target = world.folder / world.own_folder / share.name
    target.parent.mkdir(parents=True)
    target.write_bytes(b"already here")
    with pytest.raises(ShareError):
        place(world.context, world.room, share, data, sha256, approved=False)
    assert room_files(world) == {f"{world.own_folder}/{share.name}": b"already here"}
    assert world.content.accepted(world.room, "file_version") == []
