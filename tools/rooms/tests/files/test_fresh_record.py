"""The sync record belongs to one folder and membership: a gone or new folder deletes nothing."""

import json
import os
import shutil
import time
from types import SimpleNamespace

import pytest
from fakes.files_room import FakeClock, make_sync, settle

from signal_rooms.files import FileSync, SyncState
from signal_rooms.files import walk as walk_module
from signal_rooms.files.folder_mark import marker as marker_module


def _posted(content, records):
    """(path, sha256) of each posted record."""
    fields = [content.items.store.fields(r.hash) for r in records]
    return sorted((f["path"], f["sha256"]) for f in fields)


def _member(tmp_path, content, folder):
    """A FileSync whose membership name the test can change through the returned list."""
    membership = ["first"]
    state = SyncState(tmp_path / "member.json")
    clock = FakeClock()
    admission = lambda: membership[0]  # noqa: E731
    sync = FileSync(content.room.room, folder, state, admission=admission, monotonic=clock)
    return sync, membership


@pytest.mark.parametrize("how", ["rejoined", "moved_and_recreated", "missing"])
def test_a_gone_or_new_folder_posts_no_delete(tmp_path, how):
    """Regression: each of these once posted a delete of every file, for the whole room."""
    _, content, folder = make_sync(tmp_path)
    sync, membership = _member(tmp_path, content, folder)
    (folder / "a.txt").write_bytes(b"a")
    assert len(sync.tick(content)) == 1
    if how == "rejoined":  # left and deleted the local copy: the folder itself stays
        (folder / "a.txt").unlink()
        membership[0] = "second"
    else:
        os.rename(folder, tmp_path / "moved")
        if how == "missing":
            assert settle(sync, content) == []
        folder.mkdir()
    assert settle(sync, content) == []
    assert sync.state.items() == []  # so transfer fetches the file again
    assert [row.path for row in sync.rows(content)] == ["a.txt"]


def test_files_already_there_are_matched_against_history(tmp_path):
    _, content, folder = make_sync(tmp_path)
    sync, membership = _member(tmp_path, content, folder)
    names = ("same.txt", "old.txt", "gone.txt", "mine.txt")
    for name in names:
        (folder / name).write_bytes(b"v1 " + name.encode())
    first = {content.items.store.fields(r.hash)["path"]: r.hash for r in sync.tick(content)}
    for name in names[:2]:
        (folder / name).write_bytes(b"version 2 " + name.encode())
    (folder / "gone.txt").unlink()
    assert len(settle(sync, content)) == 3
    membership[0] = "second"
    (folder / "old.txt").write_bytes(b"v1 old.txt")
    (folder / "gone.txt").write_bytes(b"v1 gone.txt")
    (folder / "mine.txt").write_bytes(b"my own text")
    assert [path for path, _ in _posted(content, sync.tick(content))] == ["mine.txt"]
    assert sync.state.get("old.txt").version == first["old.txt"]  # behind, so transfer updates it
    assert sync.state.get("gone.txt").version == first["gone.txt"]  # so transfer removes it
    assert sync.state.get("same.txt").sha256 == sync.manifest(content)["same.txt"].current.sha256
    # Once matched, putting old content back is an ordinary edit again.
    (folder / "same.txt").write_bytes(b"v1 same.txt")
    assert [path for path, _ in _posted(content, sync.tick(content))] == ["same.txt"]


def test_deleting_everything_inside_the_folder_is_posted(tmp_path):
    sync, content, folder = make_sync(tmp_path)
    (folder / "sub").mkdir()
    for name in ("a.txt", "sub/b.txt"):
        (folder / name).write_bytes(b"x")
    assert len(sync.tick(content)) == 2
    for name in ("a.txt", "sub/b.txt"):
        (folder / name).unlink()
    (folder / "sub").rmdir()
    assert _posted(content, settle(sync, content)) == [("a.txt", None), ("sub/b.txt", None)]


def test_a_record_from_before_folders_were_named_starts_fresh(tmp_path):
    sync, content, folder = make_sync(tmp_path)
    for name in ("a.txt", "b.txt"):
        (folder / name).write_bytes(name.encode())
    assert len(sync.tick(content)) == 2
    path = tmp_path / "files.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({"v": old["v"], "files": old["files"]}), encoding="utf-8")
    (folder / "b.txt").unlink()
    again = FileSync(
        sync.room_id, folder, SyncState(path), admission=lambda: "us", monotonic=FakeClock()
    )
    assert settle(again, content) == []


def test_a_missing_folder_also_drops_the_cached_hashes(tmp_path):
    """Regression: a new folder's file with the old size and mtime was taken for the old text."""
    sync, content, folder = make_sync(tmp_path)
    (folder / "a.txt").write_bytes(b"room text")
    stamp = (folder / "a.txt").stat().st_mtime_ns
    assert len(sync.tick(content)) == 1
    os.utime(folder / "a.txt", ns=(stamp + 10**9, stamp + 10**9))
    sync.tick(content)  # hashed again, so the cache holds this stamp
    os.rename(folder, tmp_path / "moved")
    sync.tick(content)
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"mine text")
    os.utime(folder / "a.txt", ns=(stamp + 10**9, stamp + 10**9))
    assert [path for path, _ in _posted(content, sync.tick(content))] == ["a.txt"]


class _OneInode:
    """`os` as the marker module sees it, with every file reporting the same inode."""

    def __getattr__(self, name):
        return getattr(os, name)

    def fstat(self, fd):
        return SimpleNamespace(st_ino=1, st_ctime_ns=os.fstat(fd).st_ctime_ns)


@pytest.mark.parametrize("marker", ["gone", "garbled", "folder", "restored"])
def test_a_folder_recreated_on_the_same_inode_posts_no_delete(tmp_path, monkeypatch, marker):
    """Regression: ext4 reuses device and inode on `rm -rf d; mkdir d`."""
    monkeypatch.setattr(walk_module, "_identity", lambda st: "1:1")
    if marker == "restored":  # the marker's inode is reused too: only its ctime is left
        monkeypatch.setattr(marker_module, "os", _OneInode())
    sync, content, folder = make_sync(tmp_path)
    (folder / "a.txt").write_bytes(b"a")
    assert len(sync.tick(content)) == 1
    mark = (folder / ".signal-folder").read_bytes()
    shutil.rmtree(folder)
    time.sleep(0.05)  # past the filesystem's ctime step
    folder.mkdir()
    if marker == "restored":  # a backup brings the id back, in a new file
        (folder / ".signal-folder").write_bytes(mark)
    elif marker == "garbled":
        (folder / ".signal-folder").write_bytes(b"not an id")
    elif marker == "folder":
        (folder / ".signal-folder").mkdir()
    assert settle(sync, content) == []
    assert sync.state.items() == []


def test_a_folder_moved_away_and_back_posts_no_delete(tmp_path):
    """Same folder and marker again, but we saw it gone: the record didn't survive that."""
    sync, content, folder = make_sync(tmp_path)
    (folder / "a.txt").write_bytes(b"a")
    assert len(sync.tick(content)) == 1
    os.rename(folder, tmp_path / "moved")
    assert settle(sync, content) == []
    (tmp_path / "moved" / "a.txt").unlink()
    os.rename(tmp_path / "moved", folder)
    assert settle(sync, content) == []


def test_a_folder_unlisted_at_first_is_still_matched_against_history(tmp_path, monkeypatch):
    _, content, folder = make_sync(tmp_path)
    sync, membership = _member(tmp_path, content, folder)
    (folder / "sub").mkdir()
    (folder / "sub" / "x.txt").write_bytes(b"old")
    assert len(sync.tick(content)) == 1
    (folder / "sub" / "x.txt").write_bytes(b"newer")
    assert len(sync.tick(content)) == 1
    membership[0] = "second"
    (folder / "sub" / "x.txt").write_bytes(b"old")
    real = os.scandir

    def scandir(path):
        if str(path).endswith("sub"):
            raise PermissionError
        return real(path)

    with monkeypatch.context() as patch:
        patch.setattr(walk_module.os, "scandir", scandir)
        assert settle(sync, content) == []
    assert settle(sync, content) == []  # an old copy, not a new edit
    assert sync.state.get("sub/x.txt") is not None
