"""The runner: a rename never loses the only copy, empty files, and a kicked member."""

import os
import threading
from types import SimpleNamespace

import pytest
from fakes.files_room import settle
from fakes.transfer_env import FakeLink, fake_engine, member, serving, sha_of

from signal_rooms.files import FileSync, SyncState
from signal_rooms.files.transfer import TransferRunner, disk
from signal_rooms.files.transfer import runner as runner_module

A = member("a")
STOP = threading.Event()


@pytest.fixture
def rig(env):
    link = FakeLink({A.node: serving(b"unused")})
    engine = fake_engine(env, [A], link)
    # A short state folder: part names are long, and Windows paths stop at 260.
    (env.tmp / "s").mkdir()
    runner = TransferRunner(env.tmp / "s", lambda room: env.sync, engine)
    return runner, link


def test_a_rename_that_cannot_be_placed_keeps_the_old_file(env, rig, monkeypatch):
    runner, _ = rig
    old = env.put("old.txt", b"content")
    env.tombstone("old.txt", (old.item,))
    env.post("new.txt", b"content")
    (env.folder / "new.txt" / "sub").mkdir(parents=True)  # in the way
    runner.tick_all(STOP)
    runner.tick_all(STOP)
    assert (env.folder / "old.txt").read_bytes() == b"content"

    (env.folder / "new.txt" / "sub").rmdir()
    later = runner_module.time.monotonic() + 61
    monkeypatch.setattr(runner_module.time, "monotonic", lambda: later)
    runner.tick_all(STOP)
    runner.tick_all(STOP)
    assert (env.folder / "new.txt").read_bytes() == b"content"
    assert not (env.folder / "old.txt").exists()


def test_empty_needs_no_request(env, rig):
    runner, link = rig
    env.post("empty.txt", b"")
    runner.tick_all(STOP)
    assert (env.folder / "empty.txt").read_bytes() == b""
    assert link.sent == []


def test_a_kicked_member_serves_and_asks_nothing(env, rig):
    runner, link = rig
    kept = env.put("kept.txt", b"ours")
    runner.tick_all(STOP)
    assert runner.index.find(env.room_id, kept.sha256)
    env.post("later.txt", b"theirs")
    env.content.can_post = lambda *args: False
    runner.tick_all(STOP)
    assert runner.index.find(env.room_id, kept.sha256) is None
    assert link.sent == []


@pytest.mark.parametrize("theirs", ["place", "remove"])
def test_an_edit_posted_during_a_tick_is_left_on_disk(env, rig, monkeypatch, theirs):
    """Regression: the plan was older than our edit, so theirs went over it."""
    runner, link = rig
    ours = env.put("a.txt", b"one")
    env.sync.tick(env.content)
    if theirs == "place":
        env.post("a.txt", b"theirs", (ours.item,))
    else:
        env.tombstone("a.txt", (ours.item,))
        env.post("other.txt", b"something to fetch")
    wanted = {b"theirs": serving(b"theirs"), b"something to fetch": serving(b"something to fetch")}

    def edit_then_reply(body):
        (env.folder / "a.txt").write_bytes(b"my edit")
        env.content._ts -= 100  # our clock is behind, so theirs stays current
        env.sync.tick(env.content)
        return next(r(body) for data, r in wanted.items() if sha_of(data) == body["sha256"])

    link.behaviours[A.node] = edit_then_reply
    runner.tick_all(STOP)
    assert link.sent
    assert (env.folder / "a.txt").read_bytes() == b"my edit"
    if theirs == "remove":
        return
    # Theirs stayed current, so it takes the path once our edit is safe in its conflict copy.
    link.behaviours[A.node] = serving(b"theirs")
    later = runner_module.time.monotonic() + 61
    monkeypatch.setattr(runner_module.time, "monotonic", lambda: later)
    runner.tick_all(STOP)
    assert (env.folder / "a.txt").read_bytes() == b"theirs"
    (copy,) = env.folder.glob("a (conflict from *).txt")
    assert copy.read_bytes() == b"my edit"


def test_the_disk_reserve_counts_every_started_file(env, rig, monkeypatch):
    """Regression: each file was checked alone, so together they filled the disk."""
    runner, link = rig
    files = [bytes([n]) * 400_000 for n in range(10)]
    for n, data in enumerate(files):
        env.post(f"{n}.bin", data)
    by_sha = {sha_of(data): serving(data) for data in files}
    link.behaviours[A.node] = lambda body: by_sha[body["sha256"]](body)
    total, free_seen = disk.DISK_RESERVE_BYTES + 1_000_000, []

    def usage(path):
        used = sum(f.stat().st_size for f in env.tmp.rglob("*") if f.suffix in (".bin", ".part"))
        free_seen.append(total - used)
        return SimpleNamespace(free=total - used)

    monkeypatch.setattr(disk.shutil, "disk_usage", usage)
    for _ in range(5):
        runner.tick_all(STOP)
    assert min(free_seen) >= disk.DISK_RESERVE_BYTES
    assert list(env.folder.glob("*.bin"))


@pytest.mark.parametrize("how", ["rename", "copy"])
def test_keeping_the_losing_version_stays_kept(env, rig, how):
    """Regression: the losing text put over the file was taken for our own crashed place, so the
    winner came straight back and the text left the folder."""
    runner, link = rig
    first = env.put("a.txt", b"one")
    env.post("a.txt", b"A text", (first.item,))
    env.post("a.txt", b"B text", (first.item,))  # posted later, so it wins
    by_sha = {sha_of(data): serving(data) for data in (b"A text", b"B text")}
    link.behaviours[A.node] = lambda body: by_sha[body["sha256"]](body)
    runner.tick_all(STOP)
    ours = env.folder / "a.txt"
    (copy,) = env.folder.glob("a (conflict from *).txt")
    assert (ours.read_bytes(), copy.read_bytes()) == (b"B text", b"A text")

    if how == "rename":
        os.replace(copy, ours)
    else:
        ours.write_bytes(copy.read_bytes())
    settle(env.sync, env.content)
    runner.tick_all(STOP)

    state = SyncState(env.tmp / "two.json")
    two = FileSync(env.room_id, env.tmp / "two", state, admission=lambda: "us")
    two.folder.mkdir()
    (env.tmp / "t").mkdir()
    engine = fake_engine(env, [A], link)
    TransferRunner(env.tmp / "t", lambda room: two, engine).tick_all(STOP)
    for folder in (env.folder, two.folder):
        shared = {f.name: f.read_bytes() for f in folder.iterdir() if f.name[0] != "."}
        assert shared == {"a.txt": b"A text"}
