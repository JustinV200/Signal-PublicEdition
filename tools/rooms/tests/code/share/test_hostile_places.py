"""The security table, part 2: places, names, links, other repos and odd path shapes."""

import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fakes.files_room import make_dir_link
from fakes.wip_repos import make_clone

from signal_rooms.code.repos import link_repo
from signal_rooms.code.share import ShareError
from signal_rooms.code.share import source as source_module

from .conftest import put_file, room_files

# --- refused: places and names ---


def _state_part(world):
    return put_file(world, ".state/x")


def _cache_part(world):
    return put_file(world, "x/.CACHE/t")


def _our_state(world):
    path = world.state_dir / "notes.txt"
    path.write_text("ours")
    return path


def _git_config(world):
    return world.clone.path / ".git" / "config"


def _claude_md(world):
    return put_file(world, "CLAUDE.md")


# --- refused: links and other repos ---


def _symlink(world):
    link = world.clone.path / "link.txt"
    try:
        os.symlink(world.clone.path / "app.py", link)
    except OSError:
        pytest.skip("this account can't make symlinks")
    return link


def _junction_parent(world):
    put_file(world, "docs/d.txt")
    make_dir_link(world.clone.path / "docs", world.clone.path / "alias")
    return world.clone.path / "alias" / "d.txt"


def _junction_itself(world):
    outside = world.tmp / "outside"
    outside.mkdir()
    make_dir_link(outside, world.clone.path / "alias")
    return world.clone.path / "alias"


def _hardlink(world):
    os.link(world.clone.path / ".env", world.clone.path / "notes.txt")
    return world.clone.path / "notes.txt"


def _nested_repo(world):
    path = put_file(world, "nested/n.txt")
    subprocess.run(["git", "init", "-q", str(path.parent)], check=True)
    return path


def _submodule(world):
    args = ["-c", "protocol.file.allow=always", "submodule", "add", "-q"]
    world.clone.git(*args, str(world.remote), "dep")
    return world.clone.path / "dep" / "app.py"


def _unlinked(world):
    return make_clone(world.tmp, world.remote, "other").path / "app.py"


def _other_room(world):
    other = make_clone(world.tmp, world.remote, "other")
    link_repo(world.target("ee" * 32), other.path)
    return other.path / "app.py"


def _dot_git_in_secrets(world):
    path = put_file(world, "secrets/a.txt")
    (path.parent / ".git").write_text(f"gitdir: {world.clone.path / '.git'}\n")
    return path


def _forged_worktree_in_secrets(world):
    path = put_file(world, "secrets/a.txt")
    entry = world.clone.path / ".git" / "worktrees" / "fake"
    entry.mkdir(parents=True)
    (entry / "gitdir").write_text(f"{path.parent / '.git'}\n")
    (entry / "HEAD").write_text("ref: refs/heads/main\n")
    (entry / "commondir").write_text("../..\n")
    (path.parent / ".git").write_text(f"gitdir: {entry}\n")
    return path


# --- refused: path shapes ---


def _relative(world):
    return "app.py"


def _dot_dot(world):
    put_file(world, "sub/s.txt")
    return f"{world.clone.path}{os.sep}sub{os.sep}..{os.sep}app.py"


def _stream(world):
    return f"{world.clone.path / 'app.py'}:hidden"


def _device(world):
    return "\\\\?\\" + str(world.clone.path / "app.py")


def _unc(world):
    return "\\\\host\\x"


def _short_env(world):
    if sys.platform != "win32":
        pytest.skip("8.3 names are a Windows thing")
    long = world.clone.path / ".env"
    buffer = ctypes.create_unicode_buffer(1000)
    ctypes.windll.kernel32.GetShortPathNameW(str(long), buffer, 1000)
    if "~" not in Path(buffer.value).name:
        pytest.skip("this volume makes no 8.3 names")
    return buffer.value


@pytest.mark.parametrize(
    "make",
    [
        _state_part,
        _cache_part,
        _our_state,
        _git_config,
        _claude_md,
        _symlink,
        _junction_parent,
        _junction_itself,
        _hardlink,
        _nested_repo,
        _submodule,
        _unlinked,
        _other_room,
        _dot_git_in_secrets,
        _forged_worktree_in_secrets,
        _relative,
        _dot_dot,
        _stream,
        _device,
        _unc,
        _short_env,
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


def test_network_gitdir_is_refused_without_touching_it(world, monkeypatch):
    path = put_file(world, "w/w.txt")
    (path.parent / ".git").write_text("gitdir: \\\\host\\x\n")

    def no_git(*args, **kwargs):
        raise AssertionError("git ran")

    monkeypatch.setattr(source_module, "run_git", no_git)
    started = time.monotonic()
    with pytest.raises(ShareError):
        world.share(path)
    assert time.monotonic() - started < 2
