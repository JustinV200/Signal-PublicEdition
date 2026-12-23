"""Serving chunks: never under FileSync.lock, only what the record says, only to members."""

import base64
import os
import threading
from types import SimpleNamespace

import pytest
from fakes.files_room import make_dir_link
from fakes.transfer_env import edit_after, sha_of

from signal_rooms.files import SyncRecord
from signal_rooms.files.transfer import ServeIndex, chunk_registration
from signal_rooms.files.transfer import place as place_module
from signal_rooms.files.transfer.serve import chunk_handler
from signal_rooms.sync import PeerKind, Sender
from signal_rooms.sync.protocol import refusal
from signal_rooms.wire import Request
from signal_rooms.wire.types import CHUNK_MAX

DATA = bytes(range(256)) * 4800  # 1.17 MiB: three chunks


def indexed(env, path="docs/big.bin", data=DATA):
    """Write `data` into the room folder and index it as the sync record would."""
    target = env.folder / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    st = target.stat()
    record = SyncRecord(path, sha_of(data), st.st_size, st.st_mtime_ns, "ab" * 32, 1)
    index = ServeIndex()
    index.refresh(env.room_id, env.folder, [(path, record)])
    return index, chunk_handler(index)


def ask(env, handler, sha, offset=0, length=CHUNK_MAX):
    body = {"sha256": sha, "offset": offset, "length": length}
    return handler(Request("chunk", env.room_id, body), None)


def test_serves_chunk_while_filesync_locked(env):
    """The deadlock guard: the handler runs while the scanner holds FileSync.lock."""
    _, handler = indexed(env)
    results = []
    with env.sync.lock:
        worker = threading.Thread(
            target=lambda: results.append(ask(env, handler, sha_of(DATA), CHUNK_MAX))
        )
        worker.start()
        worker.join(5)
        assert not worker.is_alive(), "chunk handler waited for FileSync.lock"
    reply = results[0]
    assert reply["offset"] == CHUNK_MAX
    assert base64.b64decode(reply["data"]) == DATA[CHUNK_MAX : 2 * CHUNK_MAX]


def test_an_edit_right_after_a_place_is_not_offered(env, monkeypatch):
    """Regression: the record took the edit's size and mtime with the room's sha, so the edited
    bytes were offered under that sha."""
    version, part = env.post("a.txt", b"room version"), env.part(b"room version")
    edit_after(monkeypatch, place_module.os, "replace", env.folder / "a.txt", b"my own edit")
    place_module.place_version(env.sync, env.content, version, part)
    for _ in range(3):
        env.sync.tick(env.content)
    index = ServeIndex()
    index.refresh(env.room_id, env.folder, env.sync.state.items())
    assert index.find(env.room_id, sha_of(b"room version")) is None


def _edited(env, index):
    (env.folder / "docs/big.bin").write_bytes(DATA + b"x")


def _swapped_for_link(env, index):
    moved = env.folder / "moved"
    os.rename(env.folder / "docs", moved)
    make_dir_link(moved, env.folder / "docs")


@pytest.mark.parametrize(
    "mutate, sha, offset, length",
    [
        (None, "00" * 32, 0, CHUNK_MAX),
        (_edited, sha_of(DATA), 0, CHUNK_MAX),
        (_swapped_for_link, sha_of(DATA), 0, CHUNK_MAX),
        (None, sha_of(DATA), len(DATA), CHUNK_MAX),
        (None, sha_of(DATA), len(DATA) - 10, 100),  # a range running past the end: no short read
    ],
    ids=[
        "unknown sha",
        "edited since indexed",
        "dir link swapped in",
        "offset past end",
        "range past end",
    ],
)
def test_serve_refusals(env, mutate, sha, offset, length):
    index, handler = indexed(env)
    if mutate:
        mutate(env, index)
    with pytest.raises(ValueError):
        ask(env, handler, sha, offset, length)


def _room(live=True, ours="full_trust", theirs="full_trust"):
    return SimpleNamespace(
        content_open=lambda: live, own_mode=lambda: ours, mode_of=lambda key: theirs
    )


@pytest.mark.parametrize(
    ("kind", "room", "allowed"),
    [
        (PeerKind.MEMBER, _room(), True),
        (PeerKind.PENDING, _room(), False),
        (PeerKind.PAIRED, _room(), False),
        (PeerKind.KICKED, _room(), False),
        (PeerKind.NONE, _room(), False),
        (PeerKind.MEMBER, _room(theirs="secure"), False),
        (PeerKind.MEMBER, _room(ours="secure"), False),
        (PeerKind.MEMBER, _room(live=False), False),
    ],
    ids=[
        "member",
        "pending",
        "paired",
        "kicked",
        "none",
        "they are secure",
        "we are secure",
        "ended",
    ],
)
def test_chunk_policy_table(kind, room, allowed):
    sender = Sender("n" * 64, "k" * 64, kind, room, "ab" * 32)
    assert (refusal(chunk_registration(ServeIndex()), sender) is None) is allowed
