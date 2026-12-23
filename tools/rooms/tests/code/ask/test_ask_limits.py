"""Which repo answers, how often one may ask, and how much code goes into the folder."""

import threading

import pytest
from fakes.wip_repos import make_clone, make_remote

from signal_rooms.code.ask import tree
from signal_rooms.code.ask.model import Ask, Refused

OTHER_ROOM = "f" * 64


def _ask(w, number, sender="a", repo=None, room=None):
    ask = Ask(room or w.room, w.key[sender], f"{number:032x}", "q", repo, 0)
    w.service.offer(ask)
    return ask


def _finish(w, ask):
    w.service.run_next(threading.Event())
    return w.service.result(ask.room, ask.sender, ask.ask)


@pytest.mark.parametrize(
    ("case", "error"),
    [
        ("unshared id", "no shared repo here"),
        ("another room's id", "no shared repo here"),
        ("two shared, no id", "name the repo"),
    ],
)
def test_repo_choice(world, tmp_path, case, error):
    w = world()
    (tmp_path / "other").mkdir()
    clone = make_clone(tmp_path / "other", make_remote(tmp_path / "other"), "clone")
    room = OTHER_ROOM if case == "another room's id" else w.room
    other = w.link(room, clone.path)
    if case == "unshared id":
        w.rules(other.id, {"shared": False})
    wanted = None if case == "two shared, no id" else other.id
    assert _finish(w, _ask(w, 1, repo=wanted)).error == error
    assert not w.sessions.starts


@pytest.mark.parametrize("case", ["20 an hour", "2 open in total"])
def test_cost_limits(world, case):
    w = world()
    if case == "2 open in total":
        _ask(w, 1, "a")
        _ask(w, 2, "c")
        with pytest.raises(Refused, match="too many questions"):
            _ask(w, 3, "b")
        return
    for number in range(20):
        # An unknown room fails at once, and the limit counts a member across rooms.
        _finish(w, _ask(w, number, room=OTHER_ROOM))
    with pytest.raises(Refused, match="too many questions"):
        _ask(w, 20)


@pytest.mark.parametrize(
    ("limit", "value", "seen", "error"),
    [
        ("MAX_FILE_BYTES", 100, [["README.md", "app.py"]], None),
        ("MAX_FILES", 1, [], "the code is too large to share"),
        ("MAX_TOTAL_BYTES", 100, [], "the code is too large to share"),
    ],
)
def test_size_limits(world, monkeypatch, limit, value, seen, error):
    w = world()
    w.clone.write("big.txt", "x" * 200)
    monkeypatch.setattr(tree.select, limit, value)
    assert _finish(w, _ask(w, 1)).error == error
    assert w.sessions.seen == seen
