"""What the lean rules may never cost: work git reports, and what was asked for by name."""

import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

import pytest
from support.git_repos import commit, git, make_repo
from support.pc import write

from signal_backup.engine import snapshot_path
from signal_backup.parts import Excludes
from signal_backup.staging.copies import is_fully_listed


def _signal(paths, ignored: str = ".scratch/\n.claude/\nnode_modules/\n") -> Path:
    """The checkout as a repo, with a .gitignore commit."""
    make_repo(paths.repo_root)
    commit(paths.repo_root, ".gitignore", ignored)
    return paths.repo_root


def _copy(repo: Path, folder: Path, files: dict[str, str] | None = None) -> Path:
    """A linked worktree at `folder` with `files` committed on its branch."""
    git(repo, "worktree", "add", "-q", "-b", folder.name, str(folder))
    for name, text in (files or {}).items():
        write(folder / name, text)
    if files:
        git(folder, "add", "-f", "-A")
        git(folder, "commit", "-q", "-m", "files")
    return folder


def _backup(stage, restic):
    """(staging, result, is_saved) of one real snapshot."""
    staging = stage()
    result = restic.backup(staging.roots, staging.exclude_file, "pc", 1)
    held = {entry.path for entry in restic.ls(result.snapshot_id) if entry.type == "file"}
    return staging, result, lambda path: snapshot_path(path) in held


def _settings(paths, **sources: list) -> None:
    lines = []
    for key, value in sources.items():
        entries = ", ".join(f"'{path}'" for path in value)
        lines.append(f"{key} = [{entries}]")
    write(paths.settings_file, "[sources]\n" + "\n".join(lines) + "\n")


def _break(worktree: Path) -> None:
    """Point its .git file nowhere. The file is hidden on Windows, which refuses to rewrite it."""
    (worktree / ".git").unlink()
    write(worktree / ".git", "gitdir: /nowhere\n")


@pytest.mark.needs_restic
def test_changed_git_files_beat_every_lean_rule(paths, restic, stage):
    repo = _signal(paths)
    tracked = {".scratch/shot.png": "1", "tools/x/.logs/run.log": "1"}
    for name, text in tracked.items():
        write(repo / name, text)
    git(repo, "add", "-f", "-A")
    git(repo, "commit", "-q", "-m", "tracked")
    copy = _copy(
        repo,
        repo / ".claude" / "worktrees" / "w",
        {"src/[id].tsx": "1", ".scratch/pic.png": "1", "src/same.py": "1"},
    )
    outside = _copy(repo, repo.parent / "out")
    changed = [repo / name for name in tracked]
    changed += [copy / "src/[id].tsx", copy / ".scratch/pic.png"]
    for file in changed:
        file.write_text("2", encoding="utf-8")
    nested = make_repo(copy / "nested")
    changed += [
        write(copy / "new.py"),
        write(copy / ".scratch" / "notes.md"),
        write(nested / "code.py"),
        write(outside / "work.py"),
    ]
    unwanted = [
        write(nested / "node_modules" / "p.js"),
        write(nested / "raw" / "big.bin"),
        write(copy / ".scratch" / "frame.png"),
        copy / "src/same.py",
        copy / ".gitignore",
    ]
    _settings(paths, exclude=[nested / "raw"])

    staging, result, is_saved = _backup(stage, restic)

    assert [path for path in changed if not is_saved(path)] == []
    assert [path for path in unwanted if is_saved(path)] == []
    assert not staging.problems and not result.missing
    assert staging.left_out["worktrees"][1] >= 2 and staging.left_out["evidence"][1] >= 1


@pytest.mark.needs_restic
def test_changed_files_are_saved_when_the_checkout_was_moved_behind_a_link(paths, restic, stage):
    old = _signal(paths)
    _copy(old, old / ".claude" / "worktrees" / "w", {"same.py": "1"})
    moved = old.parent / "moved"
    old.rename(moved)
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(moved), str(old))
    else:
        old.symlink_to(moved)
    copy = moved / ".claude" / "worktrees" / "w"
    write(copy / "new.py")

    staging, result, is_saved = _backup(stage, restic)

    # git names the copy by its old path, so the file may be saved under either.
    assert is_saved(copy / "new.py") or is_saved(old / copy.relative_to(moved) / "new.py")
    assert not is_saved(copy / "same.py")
    assert not staging.problems and not result.missing


@pytest.mark.needs_restic
def test_a_broken_copy_is_kept_whole(paths, restic, stage):
    repo = _signal(paths)
    copy = _copy(repo, repo / ".claude" / "worktrees" / "w", {"same.py": "1"})
    _break(copy)

    staging, _, is_saved = _backup(stage, restic)

    assert is_saved(copy / "same.py") and is_saved(copy / ".gitignore")
    assert not staging.problems


def test_a_broken_worktree_costs_nothing_else(paths, stage):
    repo = _signal(paths)
    covered = _copy(repo, repo / ".claude" / "worktrees" / "w")
    # Outside the repo roots, or a broken one would be found as a repo of its own too.
    outside = _copy(repo, repo.parent.parent / "out")
    work = write(outside / "work.py")
    _break(covered)

    staging = stage()

    assert work in staging.roots and staging.problems == []
    record = json.loads((paths.staging / "git" / "Signal.json").read_text(encoding="utf-8"))
    assert [w.get("unreadable", False) for w in record["worktrees"]].count(True) == 1
    _break(outside)
    problems = stage().problems
    assert len(problems) == 1 and str(outside.name) in problems[0]


@pytest.mark.needs_restic
def test_a_changed_live_database_is_only_saved_as_its_copy(paths, restic, stage):
    repo = _signal(paths)
    database = repo / "data.db"
    with sqlite3.connect(database) as connection:
        connection.execute("create table t (x)")
    connection.close()
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "db")
    with sqlite3.connect(database) as connection:
        connection.execute("insert into t values (1)")
    connection.close()

    _, result, is_saved = _backup(stage, restic)

    assert not is_saved(database) and is_saved(paths.staging / "db" / "signal" / "data.db")
    assert not result.missing


@pytest.mark.needs_restic
def test_extra_path_wins_over_a_lean_rule(paths, restic, stage):
    repo = _signal(paths)
    picture = write(repo / ".scratch" / "keep" / "shot.png")
    log = write(repo / "tools" / "x" / ".logs" / "run.log")
    lost = write(repo / ".scratch" / "other" / "shot.png")
    _settings(paths, extra_paths=[picture.parent, log.parent])

    _, result, is_saved = _backup(stage, restic)

    assert is_saved(picture) and is_saved(log) and not is_saved(lost)
    assert not result.missing


def _skip_worktree_edit(copy: Path) -> None:
    git(copy, "update-index", "--skip-worktree", "same.py")
    (copy / "same.py").write_text("edited", encoding="utf-8")


def _long_path(copy: Path) -> None:
    deep = os.path.join("\\\\?\\" + str(copy), "d" * 120, "e" * 120)
    os.makedirs(deep)
    with open(os.path.join(deep, "f" * 40), "w", encoding="utf-8") as file:
        file.write("work")


def _submodule(copy: Path) -> None:
    """The index entry of one is enough; its new files would be on no list."""
    git(copy, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub")
    write(copy / "sub" / "new.py")


@pytest.mark.parametrize(
    "make",
    [
        _skip_worktree_edit,
        _submodule,
        pytest.param(
            _long_path,
            marks=pytest.mark.skipif(sys.platform != "win32", reason="Windows' path limit"),
        ),
    ],
)
def test_a_copy_git_cannot_fully_list_is_kept_whole(paths, stage, make):
    repo = _signal(paths)
    copy = _copy(repo, repo / ".claude" / "worktrees" / "w", {"same.py": "1"})
    assert is_fully_listed(copy)
    make(copy)

    staging = stage()

    assert not is_fully_listed(copy)
    assert not Excludes.from_file(staging.exclude_file).rejects(copy / "same.py")
    if sys.platform == "win32":
        shutil.rmtree("\\\\?\\" + str(copy / ("d" * 120)), ignore_errors=True)


@pytest.mark.needs_restic
def test_owner_exclude_takes_a_file_and_a_folder(paths, restic, stage):
    repo = _signal(paths, "life/Raw/\n")
    recording = write(repo / "life" / "Recording 2026-01-01 101010.mp4", "v" * 10)
    raw = write(repo / "life" / "Raw" / "big.bin", "r" * 20).parent
    notes = write(repo / "life" / "notes.md")
    # restic minds case: an entry typed in the wrong one has to reach it as the disk spells it.
    typed = repo / "life" / "raw" if sys.platform == "win32" else raw
    gone = repo / "life" / "gone"
    _settings(paths, exclude=[recording, typed, gone])

    staging, result, is_saved = _backup(stage, restic)

    assert is_saved(notes) and not is_saved(recording) and not is_saved(raw / "big.bin")
    assert staging.left_out[f"yours:{recording}"] == [10, 1]
    assert staging.left_out[f"yours:{typed}"] == [20, 1]
    assert staging.left_out[f"yours:{gone}"] == "not there"
    assert not result.missing and not [w for w in staging.warnings if "exclude" in w]


def test_owner_exclude_names_changed_git_files_and_keeps_commits(paths, stage):
    project = make_repo(paths.repo_root.parent / "proj")
    commit(project, "a.txt", "1")
    (project / "a.txt").write_text("stashed", encoding="utf-8")
    git(project, "stash", "-q")
    (project / "a.txt").write_text("changed", encoding="utf-8")
    _settings(paths, exclude=[project])

    staging = stage()

    assert project / "a.txt" not in staging.roots and not staging.problems
    assert [w for w in staging.warnings if "exclude" in w and str(project / "a.txt") in w]
    bundle = paths.staging / "git" / "proj.bundle"
    heads = git(project, "bundle", "list-heads", str(bundle))
    assert "refs/heads/main" in heads and "refs/stash-entries/0" in heads


def test_ignored_files_outside_the_trees_are_sized_once(paths, stage):
    project = make_repo(paths.repo_root.parent / "proj")
    commit(project, ".gitignore", "out/\nnode_modules/\n.claude/\n")
    write(project / "out" / "a.bin", "a" * 7)
    write(project / "node_modules" / "p.js", "p" * 100)
    copy = _copy(project, project / ".claude" / "worktrees" / "w")
    write(copy / ".scratch" / "saved.txt", "s" * 50)

    assert stage().left_out["ignored:git:proj"] == [7, 1]


def test_a_private_worktree_inside_signal_is_never_asked_for(paths, stage):
    """tools/sessions private mode: no line empties it around named files, and none is saved."""
    repo = _signal(paths)
    ordinary = _copy(repo, repo / ".claude" / "worktrees" / "job")
    private = _copy(repo, repo / ".claude" / "worktrees" / "private-s-1a2b3c4d")
    for worktree in (ordinary, private):
        write(worktree / "notes.txt", "uncommitted")
        write(worktree / ".scratch" / "plan.md", "plan")

    staging = stage()

    assert ordinary / "notes.txt" in staging.roots
    lines = staging.exclude_file.read_text(encoding="utf-8").splitlines()
    assert any(str(ordinary) in line for line in lines)
    assert not any(str(private) in line for line in lines)
    assert not any("private-s-1a2b3c4d" in str(root) for root in staging.roots)
