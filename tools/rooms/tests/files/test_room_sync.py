"""The scanner end to end against real signed items in a fake room."""

import hashlib
import os
import shutil
import threading

import pytest
from fakes.files_room import make_dir_link, make_sync, settle

from signal_rooms.content import ACCEPT, verify_item
from signal_rooms.files import SyncRecord, SyncState
from signal_rooms.files import reading as reading_module
from signal_rooms.files import room_sync as room_sync_module
from signal_rooms.files import walk as walk_module


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _fields(content, record):
    return content.items.store.fields(record.hash)


def test_local_edit_makes_one_signed_version(tmp_path):
    sync, content, folder = make_sync(tmp_path)
    (folder / "notes.md").write_bytes(b"one")
    (first,) = sync.tick(content)
    verify_item(first.to_json())
    assert content.items.verdict(first.hash).status == ACCEPT
    assert _fields(content, first) == {
        "path": "notes.md", "sha256": _sha(b"one"), "size": 3, "exec": False,
        "base": [], "by": "member",
    }  # fmt: skip
    assert sync.tick(content) == []
    (folder / "notes.md").write_bytes(b"two!")
    (second,) = sync.tick(content)
    assert _fields(content, second)["base"] == [first.hash]
    row = sync.rows(content)[0]
    assert row.synced and row.synced_at is not None and row.path == "notes.md"


def test_rename_is_delete_plus_add(tmp_path):
    sync, content, folder = make_sync(tmp_path)
    (folder / "a.txt").write_bytes(b"data")
    (old,) = sync.tick(content)
    os.rename(folder / "a.txt", folder / "b.txt")
    posted = {_fields(content, r)["path"]: r for r in settle(sync, content)}
    assert posted.keys() == {"a.txt", "b.txt"}
    tomb, added = _fields(content, posted["a.txt"]), _fields(content, posted["b.txt"])
    assert tomb["sha256"] is None and tomb["base"] == [old.hash]
    assert added["sha256"] == _sha(b"data") and added["base"] == []
    os.rename(folder / "b.txt", folder / "B.txt")
    (case,) = sync.tick(content)
    fields = _fields(content, case)
    assert fields["path"] == "B.txt" and fields["base"] == [posted["b.txt"].hash]


@pytest.mark.parametrize("how", ["unlistable", "root_unlistable", "became_link"])
def test_never_tombstones_without_proof(tmp_path, monkeypatch, how):
    sync, content, folder = make_sync(tmp_path)
    (folder / "sub").mkdir()
    (folder / "sub" / "x.txt").write_bytes(b"x")
    assert len(sync.tick(content)) == 1
    if how == "became_link":
        outside = tmp_path / "outside"
        outside.mkdir()
        shutil.rmtree(folder / "sub")
        make_dir_link(outside, folder / "sub")
    else:
        real = os.scandir
        target = "sub" if how == "unlistable" else "folder"

        def scandir(path):
            if str(path).endswith(target):
                raise PermissionError
            return real(path)

        monkeypatch.setattr(walk_module.os, "scandir", scandir)
    assert settle(sync, content) == []
    assert [key for key, _ in sync.state.items()] == ["sub/x.txt"]


def test_secure_room_posts_nothing(tmp_path):
    sync, content, folder = make_sync(tmp_path, mode="secure")
    (folder / "a.txt").write_bytes(b"x")
    assert sync.tick(content) == []
    assert content.items.store.index.items() == []


def test_rows_answer_while_a_file_is_being_hashed(tmp_path, monkeypatch):
    sync, content, folder = make_sync(tmp_path)
    (folder / "a.txt").write_bytes(b"x")
    hashing, finish = threading.Event(), threading.Event()
    real = reading_module.hash_stable

    def slow_hash(*args):
        hashing.set()
        finish.wait(30)
        return real(*args)

    monkeypatch.setattr(reading_module, "hash_stable", slow_hash)
    scan = threading.Thread(target=sync.tick, args=(content,))
    listed: list = []
    lister = threading.Thread(target=lambda: listed.append(sync.rows(content)))
    scan.start()
    try:
        assert hashing.wait(5)
        lister.start()
        lister.join(5)
        assert listed == [[]]
    finally:
        finish.set()
        scan.join()


def test_scan_runs_under_the_lock(tmp_path, monkeypatch):
    """U23 places and removes files under the lock, so the scan must be inside it."""
    sync, content, folder = make_sync(tmp_path)
    (folder / "a.txt").write_bytes(b"x")
    real = room_sync_module.scan_folder
    seen = []

    def scan(path):
        seen.append(sync.lock.locked())
        return real(path)

    monkeypatch.setattr(room_sync_module, "scan_folder", scan)
    sync.tick(content)
    assert seen == [True]


def test_record_with_real_nanosecond_mtime_survives_reload(tmp_path):
    """Regression: mtime_ns ~1.7e18 once failed to load, dropping every record on restart."""
    state = SyncState(tmp_path / "files.json")
    record = SyncRecord("a.txt", "ab" * 32, 5, 1_700_000_000_123_456_789, "cd" * 32, 1)
    state.put("a.txt", record)
    state.save()
    again = SyncState(tmp_path / "files.json")
    again.load()
    assert again.get("a.txt") == record
