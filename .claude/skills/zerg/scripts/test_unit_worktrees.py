"""Test for zerg unit worktrees against a throwaway git repo (never this repo)."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from unit_worktrees import WorktreeError, collect, create_worktrees, remove_worktrees


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
    ).stdout


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_units_get_the_uncommitted_base_and_only_owned_changes_merge(tmp_path):
    base = tmp_path / "repo"
    base.mkdir()
    _git(base, "init", "-q")
    _git(base, "config", "user.name", "t")
    _git(base, "config", "user.email", "t@example.com")
    (base / "a.py").write_text("a\n")
    (base / "b.py").write_text("b\n")
    (base / ".gitignore").write_text(".claude/worktrees/\n")
    _git(base, "add", "-A")
    _git(base, "commit", "-qm", "init")
    (base / "a.py").write_text("a-base\n")
    (base / "new.py").write_text("new\n")
    head, status = _git(base, "rev-parse", "HEAD"), _git(base, "status", "--porcelain")

    root = base / ".claude" / "worktrees" / "zerg-t"
    made = create_worktrees(base, root, ["u1", "u2"])
    u1, u2 = Path(made["worktrees"]["u1"]), Path(made["worktrees"]["u2"])
    for tree in (u1, u2):
        assert (tree / "new.py").exists()
        assert (tree / "a.py").read_text() == "a-base\n"
    assert _git(base, "rev-parse", "HEAD") == head
    assert _git(base, "status", "--porcelain") == status

    (u1 / "a.py").write_text("a-u1\n")
    (u1 / "b.py").unlink()
    (u1 / "sub").mkdir()
    (u1 / "sub" / "c.py").write_text("c\n")
    merged = collect(["a.py", "b.py", "sub/"], u1, made["snapshot"], base)
    assert merged["ok"]
    assert (base / "a.py").read_text() == "a-u1\n"
    assert not (base / "b.py").exists()
    assert (base / "sub" / "c.py").exists()

    (u2 / "d.py").write_text("d\n")
    (u2 / "e.py").write_text("e\n")
    refused = collect(["e.py"], u2, made["snapshot"], base)
    assert not refused["ok"]
    assert refused["outside"] == ["d.py"]
    assert not (base / "d.py").exists()
    assert not (base / "e.py").exists()

    remove_worktrees(base, root)
    listed = [
        x
        for x in _git(base, "worktree", "list", "--porcelain").splitlines()
        if x.startswith("worktree ")
    ]
    assert len(listed) == 1


def _make_link(link: Path, target: Path) -> bool:
    """Make a junction (Windows) or symlink at `link`; False where the OS won't allow it."""
    if sys.platform == "win32":
        done = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True
        )
        return done.returncode == 0
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        return False
    return True


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_cleanup_spares_other_worktrees_and_refuses_foreign_roots(tmp_path):
    base = tmp_path / "repo"
    base.mkdir()
    _git(base, "init", "-q")
    _git(base, "config", "user.name", "t")
    _git(base, "config", "user.email", "t@example.com")
    (base / "a.py").write_text("a\n")
    _git(base, "add", "-A")
    _git(base, "commit", "-qm", "init")
    other = base / ".claude" / "worktrees" / "zerg-t" / "agent"
    _git(base, "worktree", "add", "-q", "-b", "someone-else", str(other))
    (other / "work.py").write_text("uncommitted\n")

    assert remove_worktrees(base, other.parent)["removed"] == []
    assert (other / "work.py").exists()
    bad_roots = [base / ".claude" / "worktrees", base]
    link = tmp_path / "zerg-link"  # a zerg-* name that points at a foreign folder
    if _make_link(link, base / ".claude" / "worktrees"):
        bad_roots.append(link)
    for bad in bad_roots:
        with pytest.raises(WorktreeError):
            remove_worktrees(base, bad)
        with pytest.raises(WorktreeError):
            create_worktrees(base, bad, ["u1"])
