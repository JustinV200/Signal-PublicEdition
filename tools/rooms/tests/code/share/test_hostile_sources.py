"""The security table, part 1: what shares, and what git's and the member's rules keep back.

Real git repos, setting `on`. Part 2 is test_hostile_places.py, the races test_hostile_timing.py.
"""

from pathlib import Path

import pytest

from signal_rooms.code.share import ShareError

from .conftest import add_worktree, put_file, room_files


def _ignore(world, pattern: str) -> None:
    (world.clone.path / ".gitignore").write_text(pattern + "\n")


def _tracked(world):
    return world.clone.path / "app.py"


def _untracked(world):
    return put_file(world, "new.txt")


def _brackets(world):
    return put_file(world, "a[b].txt")


def _sibling_worktree(world):
    return add_worktree(world, world.tmp / "sibling")


def _inner_worktree(world):
    return add_worktree(world, world.clone.path / ".claude" / "worktrees" / "w")


@pytest.mark.parametrize(
    "make", [_tracked, _untracked, _brackets, _sibling_worktree, _inner_worktree]
)
def test_shared(world, make):
    path = make(world)
    data = path.read_bytes()
    reply = world.share(path)
    assert reply["state"] == "shared" and reply["path"].startswith(world.own_folder + "/")
    assert room_files(world) == {reply["path"]: data}
    assert path.read_bytes() == data


# --- refused: git's and the member's rules ---


def _ignored(world):
    _ignore(world, "*.log")
    return put_file(world, "debug.log")


def _ignored_other_case(world):
    _ignored(world)
    return world.clone.path / "DEBUG.LOG"


def _ignored_committed(world):
    path = put_file(world, "kept.log")
    world.clone.commit_all()
    _ignore(world, "*.log")
    return path


def _assume_unchanged(world):
    world.clone.git("update-index", "--assume-unchanged", "app.py")
    return world.clone.path / "app.py"


def _skip_worktree(world):
    world.clone.git("update-index", "--skip-worktree", "app.py")
    return world.clone.path / "app.py"


def _git_crypt(world):
    put_file(world, ".gitattributes", "plain.txt filter=git-crypt\n")
    return put_file(world, "plain.txt")


def _env(world):
    return world.clone.path / ".env"


def _nested_env(world):
    return put_file(world, "sub/.ENV")


def _id_rsa(world):
    return put_file(world, "id_rsa")


def _secrets(world):
    return put_file(world, "secrets/a.txt")


def _own_exclude(world):
    world.rules(exclude=["private.txt"])
    return put_file(world, "private.txt")


def _outside_folders(world):
    world.rules(folders=["docs"])
    return world.clone.path / "app.py"


def _branch(world):
    world.rules(branches=["release"])
    return world.clone.path / "app.py"


def _worktree_branch(world):
    world.rules(branches=["main"])
    return _sibling_worktree(world)


def _repo_off(world):
    world.rules(shared=False)
    return world.clone.path / "app.py"


@pytest.mark.parametrize(
    "make",
    [
        _ignored,
        _ignored_other_case,
        _ignored_committed,
        _assume_unchanged,
        _skip_worktree,
        _git_crypt,
        _env,
        _nested_env,
        _id_rsa,
        _secrets,
        _own_exclude,
        _outside_folders,
        _branch,
        _worktree_branch,
        _repo_off,
    ],
)
def test_refused(world, make):
    path = make(world)
    source = Path(path)
    before = source.read_bytes() if source.is_absolute() and source.is_file() else None
    with pytest.raises(ShareError):
        world.share(path)
    assert room_files(world) == {}
    if before is not None:
        assert source.read_bytes() == before
