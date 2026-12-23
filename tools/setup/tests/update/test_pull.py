"""The pull of `setup update`: what counts as the owner's work, and what a killed git left."""

import os
import shlex
import subprocess
from pathlib import Path

import pytest

from .conftest import RELOAD, START, STOP, World, commit, git, snapshot


@pytest.mark.parametrize("why", ["commit", "edit", "staged", "deleted", "untracked", "ignored"])
def test_a_clash_changes_nothing_and_never_stops_signal(world: World, why: str) -> None:
    notes, path = world.root / "life/notes.md", "life/notes.md"
    if why == "commit":
        commit(world.root, "life/notes.md", "mine\n")
    elif why in ("edit", "staged"):
        notes.write_text("mine\n")
        if why == "staged":
            git(world.root, "add", "-A")
    elif why == "deleted":
        notes.unlink()
    else:
        path = "life/new.md" if why == "untracked" else "mine.toml"
        commit(world.root, ".gitignore", ".venv\nnode_modules\n.setup\n*.toml\n")
        (world.root / path).write_text("mine\n")
    commit(world.upstream, path, "theirs\n")
    before = snapshot(world.root)
    assert world.update(is_yes=True) == 1
    assert world.did == []
    assert snapshot(world.root) == before
    assert not (world.root / ".setup/update-worktree").exists()
    assert path in world.said[-1] and "Nothing was changed" in world.said[-1]


@pytest.mark.parametrize("is_staged", [False, True])
def test_a_switch_that_was_killed_half_way_is_finished_by_a_later_run(
    world: World, is_staged: bool
) -> None:
    """Also when the run in between was cut off after it had staged the files that were done."""
    commit(world.root, "life/[a].md", "a local commit\n")
    (world.root / "life/[a].md").write_text("an edit\n")
    commit(world.upstream, "life/notes.md", "theirs\n")
    commit(world.upstream, "new.md", "x")
    (world.upstream / "tools/mail/uv.lock").unlink()
    commit(world.upstream, "last.md", "y")
    # What git had written when it was killed, with its index and branch still the old ones.
    (world.root / "life/notes.md").write_text("theirs\n")
    (world.root / "new.md").write_text("x")
    (world.root / "tools/mail/uv.lock").unlink()
    if is_staged:
        git(world.root, "add", "-A", "life/notes.md", "new.md", "tools/mail/uv.lock")
    assert world.update(is_yes=True) == 0
    assert (world.root / "last.md").read_text() == "y"
    assert git(world.root, "status", "--porcelain").strip() == "M life/[a].md"
    assert (world.root / "life/[a].md").read_text() == "an edit\n"


def test_a_worktree_left_by_a_killed_update_is_no_trouble(world: World) -> None:
    commit(world.root, "life/log.md", "a local commit\n")
    commit(world.upstream, "new.md", "x")
    git(world.root, "worktree", "add", "-q", "--detach", str(world.root / ".setup/update-worktree"))
    assert world.update(is_yes=True) == 0
    assert (world.root / "new.md").exists()
    assert len(git(world.root, "worktree", "list").splitlines()) == 1


def test_a_worktree_on_a_drive_that_is_away_stays_known(world: World, tmp_path: Path) -> None:
    git(world.root, "worktree", "add", "-q", "--detach", str(tmp_path / "drive"))
    (tmp_path / "drive").rename(tmp_path / "away")
    commit(world.root, "life/log.md", "a local commit\n")
    commit(world.upstream, "new.md", "x")
    assert world.update(is_yes=True) == 0
    (tmp_path / "away").rename(tmp_path / "drive")
    assert git(tmp_path / "drive", "status", "--porcelain") == ""


def test_a_merge_of_the_owners_is_refused_and_named(world: World) -> None:
    git(world.root, "checkout", "-qb", "side")
    commit(world.root, "life/side.md", "side\n")
    git(world.root, "checkout", "-q", "main")
    commit(world.root, "life/log.md", "log\n")
    git(world.root, "merge", "-q", "--no-commit", "side")
    commit(world.root, "life/only-in-merge.md", "mine\n")
    commit(world.upstream, "new.md", "x")
    before = snapshot(world.root)
    assert world.update(is_yes=True) == 1
    assert world.did == [] and snapshot(world.root) == before
    assert "life/only-in-merge.md" in world.said[-1] and "Nothing was changed" in world.said[-1]
    git(world.root, "pull", "-q", "--no-rebase", "--no-edit")  # what it says to do
    assert world.update(is_yes=True) == 0
    assert (world.root / "life/only-in-merge.md").read_text() == "mine\n"


def test_a_file_git_cut_off_is_told_apart_from_work(world: World, tmp_path: Path) -> None:
    commit(world.upstream, "life/[a].md", "old\n")
    git(world.root, "pull", "-q")
    commit(world.upstream, "life/[a].md", "theirs, a longer text\n")
    commit(world.upstream, "new.md", "all of it\n")
    (world.root / "life/[a].md").write_text("theirs, a lon")
    (world.root / "new.md").write_text("all")
    assert world.update(is_yes=True) == 1
    said = world.said[-1]
    # Literal, or git would also undo an edit in life/a.md.
    assert "checkout -- ':(literal)life/[a].md'" in said and "rm -- " in said
    assert "uncommitted work" not in said
    # From another folder too, where the same names are other files.
    for name in ("life/[a].md", "new.md"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("mine\n")
    for line in said.splitlines():
        if line.startswith("  "):
            subprocess.run(shlex.split(line), cwd=tmp_path, check=True)
    assert (tmp_path / "new.md").read_text() == "mine\n"
    assert world.update(is_yes=True) == 0


@pytest.mark.parametrize("name", ["index.lock", "refs/heads/main.lock"])
def test_a_lock_a_killed_git_left_is_named_before_signal_stops(world: World, name: str) -> None:
    commit(world.upstream, "new.md", "x")
    (world.root / ".git" / name).touch()
    assert world.update(is_yes=True) == 1
    assert world.did == []
    assert str(world.root / ".git" / name) in world.said[-1] and "safe to remove" in world.said[-1]


def test_a_git_that_fails_half_way_is_not_called_no_change(world: World) -> None:
    commit(world.upstream, "new.md", "x")
    normal = world.run

    def run(argv, cwd, is_shown):
        if argv[1:2] != ("checkout",):
            return normal(argv, cwd, is_shown)
        (world.root / "new.md").write_text("x")
        (world.root / ".git/index.lock").touch()
        return -9, ""

    world.run = run
    assert world.update(is_yes=True) == 1
    assert world.did == [STOP, RELOAD, START]
    assert "Nothing was changed" not in world.said[-1] and "already be" in world.said[-1]
    assert "index.lock" in world.said[-1]


@pytest.mark.parametrize("is_gone", [False, True])
def test_a_file_the_owner_put_where_a_folder_was_is_work(world: World, is_gone: bool) -> None:
    commit(world.upstream, "docs/a.md", "old\n")
    git(world.root, "pull", "-q")
    (world.upstream / "docs/a.md").write_text("new\n")
    if is_gone:
        (world.upstream / "docs/a.md").unlink()
    commit(world.upstream, "new.md", "x")
    (world.root / "docs/a.md").unlink()
    (world.root / "docs").rmdir()
    (world.root / "docs").write_text("mine\n")
    assert world.update(is_yes=True) == 1
    assert "uncommitted work" in world.said[-1] and "again: docs\n" in world.said[-1]
    assert "checkout --" not in world.said[-1]
    assert (world.root / "docs").read_text() == "mine\n"


def test_a_commit_made_as_git_starts_is_kept(world: World) -> None:
    commit(world.upstream, "new.md", "x")

    def commit_once() -> None:
        world.before_switch = None
        commit(world.root, "life/mine.md", "mine\n")

    world.before_switch = commit_once
    assert world.update(is_yes=True) == 1
    assert "Nothing was changed" in world.said[-1]
    assert not (world.root / "new.md").exists()
    assert git(world.root, "show", "HEAD:life/mine.md") == "mine\n"
    assert world.update(is_yes=True) == 0
    assert (world.root / "life/mine.md").read_text() == "mine\n"
    assert (world.root / "new.md").exists() and git(world.root, "status", "--porcelain") == ""


@pytest.mark.parametrize("extra", [None, "ignored", "untracked"])
def test_a_folder_that_becomes_a_file(world: World, extra: str | None) -> None:
    """Only what isn't committed in it is in the way."""
    commit(world.upstream, "docs/a.md", "a\n")
    commit(world.upstream, ".gitignore", ".venv\nnode_modules\n.setup\n*.toml\n")
    assert world.update(is_yes=True) == 0
    (world.upstream / "docs/a.md").unlink()
    (world.upstream / "docs").rmdir()
    commit(world.upstream, "docs", "a file now\n")
    path = {"ignored": "docs/mine.toml", "untracked": "docs/mine.md"}.get(extra)
    if path:
        (world.root / path).write_text("mine\n")
    assert world.update(is_yes=True) == (1 if path else 0)
    if path:
        assert path in world.said[-1] and (world.root / path).read_text() == "mine\n"
    else:
        assert (world.root / "docs").read_text() == "a file now\n"


@pytest.mark.skipif(os.name == "nt", reason="Windows file names are always text")
def test_a_name_that_is_not_utf8_is_shown(world: World) -> None:
    name = os.fsdecode(b"caf\xe9.md")
    commit(world.upstream, name, "theirs\n")
    (world.root / name).write_text("mine\n")
    assert world.update(is_yes=True) == 1
    assert "caf\\udce9.md" in world.said[-1]
    (world.root / name).unlink()
    assert world.update(is_yes=True) == 0
    assert (world.root / name).read_text() == "theirs\n"
