"""Saved places: they outlive a restart and a file that can't be read or written."""

import json
from types import SimpleNamespace

import pytest

from signal_rooms.chat.order import Line, RoomOrder, store

ROOM = "ab" * 32
T = 1_800_000_000
LIAR, LATER = "11" * 32, "22" * 32
LINES = [Line(LIAR, "m", "m", 1, 2**53 - 1)]


@pytest.fixture
def env(tmp_path):
    """A clock the test moves, a RoomOrder on it (`make`) and the places file (`path`)."""
    clock = SimpleNamespace(now=T)

    def make():
        return RoomOrder(tmp_path, lambda: clock.now, lambda: clock.now)

    path = tmp_path / "rooms" / ROOM / store.FILE_NAME
    return SimpleNamespace(clock=clock, make=make, path=path)


def _at(order, lines=LINES):
    return order.settle(ROOM, lines)[LIAR].at


def _saved(env):
    return json.loads(env.path.read_text(encoding="utf-8"))["placed"]


def _restart(env, monkeypatch):
    assert _at(env.make()) == T
    env.clock.now += 1000
    assert _at(env.make()) == T and _saved(env) == {LIAR: [T, 1]}


def _damaged(env, monkeypatch):
    env.path.parent.mkdir(parents=True)
    env.path.write_text('{"v": 1, "placed": {"x": [1, true]}}', encoding="utf-8")
    assert _at(env.make()) == T and _saved(env) == {LIAR: [T, 1]}


def _unreadable(env, monkeypatch):
    env.make().settle(ROOM, LINES)
    before = env.path.read_bytes()

    def locked(path):
        raise PermissionError("locked")

    real = store.read_text
    monkeypatch.setattr(store, "read_text", locked)
    env.clock.now += 100
    order = env.make()
    other = [*LINES, Line(LATER, "n", "n", 1, 2**53 - 1)]
    assert _at(order, other) == T + 100
    env.clock.now += 5
    assert _at(order, other) == T + 100 and env.path.read_bytes() == before
    monkeypatch.setattr(store, "read_text", real)
    env.clock.now += store.RETRY_S
    assert _at(order, other) == T  # the file's place wins
    assert _saved(env) == {LIAR: [T, 1], LATER: [T + 100, 2]}


def _failed_save(env, monkeypatch):
    def full(*args, **kwargs):
        raise OSError("disk full")

    real = store.write_json_atomic
    monkeypatch.setattr(store, "write_json_atomic", full)
    order = env.make()
    assert _at(order) == T
    monkeypatch.setattr(store, "write_json_atomic", real)
    env.clock.now += 5
    assert _at(order) == T and not env.path.exists()  # not tried again yet
    env.clock.now += store.RETRY_S
    assert _at(order) == T and _saved(env) == {LIAR: [T, 1]}


@pytest.mark.parametrize("case", [_restart, _damaged, _unreadable, _failed_save])
def test_places_survive_bad_files(env, monkeypatch, case):
    case(env, monkeypatch)
