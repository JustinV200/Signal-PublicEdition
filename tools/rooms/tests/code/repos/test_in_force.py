"""Sharing ends with the mode agreement it was chosen under; turning it off always works."""

import shutil
import subprocess
from dataclasses import replace

import pytest

from signal_rooms.choices import OUT, Agreement, read_notice
from signal_rooms.code.git import run_git
from signal_rooms.code.repos import (
    LinkedRepo,
    LinkTarget,
    RepoError,
    RepoRules,
    link_repo,
    links,
    links_in_force,
    load_links,
    set_rules,
    unlink_repo,
)

ROOM = "cd" * 32
HERE = Agreement("a" * 64, "b" * 64)
OPTED_IN_AGAIN = Agreement("a" * 64, "c" * 64)
REJOINED = Agreement("d" * 64, "e" * 64)
REPO = LinkedRepo(
    "0" * 16, "C:/clone", "https://h/x", "h/x", "origin", 1, RepoRules(exclude=("secret*",))
)


def _linked(state_dir, stamp: str | None = HERE.mode) -> None:
    links.save_links(state_dir, ROOM, links.LinksFile([REPO], stamp))


def _file(state_dir) -> bytes:
    return (state_dir / "rooms" / ROOM / "code_repos.json").read_bytes()


def _clone(path, url):
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    run_git(path, ["remote", "add", "origin", url])
    return path


@pytest.mark.parametrize(
    ("stamp", "agreement", "shared"),
    [
        (HERE.mode, HERE, True),
        (HERE.mode, OPTED_IN_AGAIN, False),
        (HERE.mode, REJOINED, False),
        (None, HERE, False),  # a file from before the stamps
        (HERE.mode, None, False),  # the room isn't open
    ],
)
def test_sharing_counts_only_under_its_agreement(tmp_path, stamp, agreement, shared):
    _linked(tmp_path, stamp)
    before = _file(tmp_path)
    [got] = links_in_force(tmp_path, ROOM, agreement)
    assert got == replace(REPO, rules=replace(REPO.rules, shared=shared))
    if agreement is None:
        assert _file(tmp_path) == before
    else:  # the reset is saved: the old agreement coming back turns nothing on
        assert links_in_force(tmp_path, ROOM, HERE)[0].rules.shared is shared


def test_a_left_room_is_written_once(tmp_path, monkeypatch):
    _linked(tmp_path)
    writes = []
    real = links.write_json_atomic
    monkeypatch.setattr(links, "write_json_atomic", lambda *a: writes.append(1) or real(*a))
    for _ in range(2):
        assert not links_in_force(tmp_path, ROOM, OUT)[0].rules.shared
    assert len(writes) == 1


def test_the_notice_names_linked_repos(tmp_path):
    _linked(tmp_path)
    assert read_notice(tmp_path, ROOM, HERE) is None
    links_in_force(tmp_path, ROOM, OPTED_IN_AGAIN)
    assert read_notice(tmp_path, ROOM, OPTED_IN_AGAIN)["dropped"] == ["linked_repos"]


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
@pytest.mark.parametrize("write", ["link", "rules"])
def test_a_write_that_is_the_first_look_still_announces_the_reset(tmp_path, write):
    _linked(tmp_path)
    target = LinkTarget(tmp_path, ROOM, OPTED_IN_AGAIN)
    new = set()
    if write == "link":
        new = {link_repo(target, _clone(tmp_path / "b", "https://h/y")).id}
    else:
        set_rules(target, REPO.id, {"exclude": ["x"]})
    assert read_notice(tmp_path, ROOM, OPTED_IN_AGAIN)["dropped"] == ["linked_repos"]
    got = links_in_force(tmp_path, ROOM, OPTED_IN_AGAIN)
    assert {repo.id for repo in got if repo.rules.shared} == new


@pytest.mark.parametrize("agreement", [OUT, None])
def test_turning_off_and_unlinking_work_while_out(tmp_path, agreement):
    _linked(tmp_path)
    target = LinkTarget(tmp_path, ROOM, agreement)
    for changes in ({"shared": True}, {"exclude": ["x"]}):
        with pytest.raises(RepoError):
            set_rules(target, REPO.id, changes)
    with pytest.raises(RepoError):
        link_repo(target, tmp_path)
    assert load_links(tmp_path, ROOM) == [REPO]
    assert not set_rules(target, REPO.id, {"shared": False}).rules.shared
    assert links.load_links_file(tmp_path, ROOM).mode_stamp == HERE.mode  # the stamp stays
    unlink_repo(tmp_path, ROOM, REPO.id)
    assert load_links(tmp_path, ROOM) == []
