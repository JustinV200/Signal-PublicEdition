"""Folder scanning: what is skipped, what can't be listed, and stable hashing."""

import dataclasses
import hashlib
import os

from fakes.files_room import make_dir_link

from signal_rooms.files import scan_folder
from signal_rooms.files import walk as walk_module
from signal_rooms.files.reading import hash_stable


def _write(folder, rel, data=b"x"):
    path = folder / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_scan_skips_excluded_and_links(tmp_path):
    outside = tmp_path / "outside"
    _write(outside, "secret.txt")
    folder = tmp_path / "room"
    for rel in ["log/x.json", "intents/a.log", "chat.md", "agent.md", ".git/config",
                ".claude/s.json", "x.tmp", "a.txt", "sub/b.txt"]:  # fmt: skip
        _write(folder, rel)
    make_dir_link(outside, folder / "link")
    scan = scan_folder(folder)
    assert sorted(scan.files) == ["a.txt", "sub/b.txt"]


def test_unlisted_folder_and_missing_root(tmp_path, monkeypatch):
    _write(tmp_path, "sub/b.txt")
    real = os.scandir

    def scandir(path):
        if str(path).endswith("sub"):
            raise PermissionError
        return real(path)

    monkeypatch.setattr(walk_module.os, "scandir", scandir)
    scan = scan_folder(tmp_path)
    assert scan.unlisted == ("sub",) and scan.files == {}
    assert scan_folder(tmp_path / "nope") is None


def test_hash_stable_none_when_file_changed(tmp_path):
    _write(tmp_path, "a.txt", b"hello")
    seen = scan_folder(tmp_path).files["a.txt"]
    assert hash_stable(tmp_path, seen) == hashlib.sha256(b"hello").hexdigest()
    assert hash_stable(tmp_path, dataclasses.replace(seen, mtime_ns=1)) is None
    assert hash_stable(tmp_path, dataclasses.replace(seen, size=99)) is None
