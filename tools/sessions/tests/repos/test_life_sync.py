"""Life sync: its skip rules, commits, stand-down cases, lock and the pre-land sync."""

import os
import time
from pathlib import Path

import pytest
from support.git_repos import commit_file, git, isolate_git, make_repo

from claude_sessions.repos.life_sync import (
    NOTHING,
    SKIPPED,
    SYNCED,
    LockBusy,
    main_checkout_lock,
    sync_life,
    sync_then_land,
)
from claude_sessions.repos.life_sync.lock import LOCK_NAME
from claude_sessions.repos.life_sync.rules import MAX_FILE_BYTES, skip_reason
from claude_sessions.repos.worktrees import LANDED, create_worktree

NOW = 2_000_000_000.0
LONG_AGO = NOW - 3600


@pytest.fixture(autouse=True)
def _git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    isolate_git(monkeypatch, tmp_path)


@pytest.mark.parametrize(
    ("path", "size", "modified", "expected"),
    [
        ("life/a.md", 10, LONG_AGO, None),
        ("tools/x.py", 10, LONG_AGO, "outside life/"),
        ("life/areas/job-search/applications.csv", 10, LONG_AGO, "the job runner commits it"),
        ("life/w/~$4 answers.docx", 10, LONG_AGO, "temporary file"),
        ("life/.env", 10, LONG_AGO, "looks like a secret"),
        ("life/x/api_token.json", 10, LONG_AGO, "looks like a secret"),
        ("life/Recording 2026-11-19.MP4", 10, LONG_AGO, "media or archive"),
        ("life/big.pdf", MAX_FILE_BYTES + 1, LONG_AGO, "over 5 MB"),
        ("life/a.md", 10, NOW - 10, "changed in the last minute"),
        ("life/gone.md", None, None, None),
        ("life/w/~$gone.docx", None, None, "temporary file"),
    ],
)
def test_skip_reason(path: str, size, modified, expected) -> None:
    assert skip_reason(path, size, modified, NOW) == expected


def _write(repo: Path, name: str, text: str = "x\n") -> None:
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text, encoding="utf-8")


def test_sync_commits_only_life_paths_and_leaves_the_rest(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _write(repo, "life/plan.md", "one\n")
    _write(repo, "life/old.md")
    _write(repo, "tools/x.py", "a\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "seed")
    _write(repo, "life/plan.md", "two\n")
    (repo / "life/old.md").unlink()
    _write(repo, "life/new dir/[x].md")  # brackets must be taken literally, not as a glob
    _write(repo, "life/w/~$lock.docx")
    _write(repo, "tools/x.py", "b\n")
    _write(repo, "other.txt")
    git(repo, "add", "other.txt")

    result = sync_life(repo, now=NOW)

    assert result.status == SYNCED
    changed = git(repo, "show", "--no-renames", "--name-status", "--format=", "HEAD").splitlines()
    assert sorted(line.split("\t", 1)[1] for line in changed) == [
        "life/new dir/[x].md",
        "life/old.md",
        "life/plan.md",
    ]
    assert git(repo, "log", "-1", "--format=%s").startswith("life: sync")
    status = git(repo, "status", "--porcelain", "--untracked-files=all").splitlines()
    assert sorted(status) == [" M tools/x.py", "?? life/w/~$lock.docx", "A  other.txt"]
    assert result.skipped == {"life/w/~$lock.docx": "temporary file"}


@pytest.mark.parametrize("state", ["detached", "other-branch", "rebase"])
def test_sync_stands_down_mid_operation(tmp_path: Path, state: str) -> None:
    repo = make_repo(tmp_path)
    if state == "detached":
        git(repo, "checkout", "-q", "--detach")
    elif state == "other-branch":
        git(repo, "checkout", "-q", "-b", "side")
    else:
        marker = Path(
            git(repo, "rev-parse", "--path-format=absolute", "--git-path", "rebase-merge")
        )
        marker.mkdir()
    _write(repo, "life/a.md")
    head = git(repo, "rev-parse", "HEAD")

    result = sync_life(repo, now=NOW)

    assert result.status == SKIPPED
    assert git(repo, "rev-parse", "HEAD") == head


def test_dry_run_reports_and_writes_nothing(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _write(repo, "life/a.md")
    _write(repo, "life/rec.mp4")
    head = git(repo, "rev-parse", "HEAD")

    result = sync_life(repo, dry_run=True, now=NOW)

    assert (result.status, result.paths) == (NOTHING, ["life/a.md"])
    assert result.skipped == {"life/rec.mp4": "media or archive"}
    assert git(repo, "rev-parse", "HEAD") == head
    assert not (repo / ".git" / "index.lock").exists()


def test_lock_is_exclusive_and_takes_over_a_stale_lock(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    with main_checkout_lock(repo, 0), pytest.raises(LockBusy), main_checkout_lock(repo, 0):
        pass
    lock = repo / ".git" / LOCK_NAME
    lock.write_text("1 1")
    old = time.time() - 700
    os.utime(lock, (old, old))

    with main_checkout_lock(repo, 0):
        assert lock.exists()
    assert not lock.exists()


def test_land_rebases_onto_live_life_notes(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    (repo / "life").mkdir()
    commit_file(repo, "life/plan.md", "".join(f"line {n}\n" for n in range(1, 7)))
    worktree = create_worktree(str(repo), "job", (tmp_path,)).path
    lines = (worktree / "life/plan.md").read_text(encoding="utf-8").splitlines(keepends=True)
    lines[0] = "branch edit\n"
    (worktree / "life/plan.md").write_text("".join(lines), encoding="utf-8")
    git(worktree, "commit", "-q", "-am", "branch change")
    # The owner's live edit in the main checkout, uncommitted and older than the quiet window.
    lines[0] = "line 1\n"
    lines[5] = "live edit\n"
    (repo / "life/plan.md").write_text("".join(lines), encoding="utf-8")
    old = time.time() - 3600
    os.utime(repo / "life/plan.md", (old, old))

    landed, synced = sync_then_land(str(worktree), (tmp_path,))

    assert landed.status == LANDED
    assert synced.status == SYNCED
    text = (repo / "life/plan.md").read_text(encoding="utf-8")
    assert "branch edit" in text and "live edit" in text
    assert git(repo, "status", "--porcelain") == ""
