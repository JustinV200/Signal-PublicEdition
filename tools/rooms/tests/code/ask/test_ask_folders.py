"""The temp folders: the sweep takes only ours, and a held folder still loses its files."""

import subprocess
import sys
import tempfile

import pytest
from fakes.files_room import make_dir_link

from signal_rooms.code.ask.tree import new_folder, remove_folder, sweep_old


@pytest.fixture
def temp(tmp_path, monkeypatch):
    folder = tmp_path / "temp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


def test_sweep_removes_ours_only_and_follows_no_link(tmp_path, temp):
    state = tmp_path / "state"
    ours, theirs = new_folder(state), new_folder(tmp_path / "other")
    (ours / "f").write_bytes(b"x")
    (ours / "f").chmod(0o444)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep").write_bytes(b"x")
    link = ours.parent / f"{ours.name}-link"
    make_dir_link(outside, link)
    sweep_old(state)
    assert not ours.exists()
    assert theirs.exists()
    assert (outside / "keep").exists()


def test_a_held_folder_still_loses_its_files(tmp_path, temp):
    """A lingering agent keeps its working folder open; it must have nothing left to read."""
    folder = new_folder(tmp_path / "state")
    (folder / "tree").mkdir()
    (folder / "tree" / "secret.py").write_bytes(b"x")
    (folder / "tree" / "secret.py").chmod(0o444)
    holder = subprocess.Popen(
        [sys.executable, "-c", "print(1, flush=True); input()"],
        cwd=folder / "tree",
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        holder.stdout.readline()
        remove_folder(folder, 0)
        assert not (folder / "tree" / "secret.py").exists()
    finally:
        holder.communicate(b"\n", timeout=10)
