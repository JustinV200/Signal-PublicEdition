"""Unpushed work: what gets bundled and taken as files, without writing to the source."""

import json
import os
from pathlib import Path

import pytest
from support.git_repos import commit, git, make_repo

from signal_backup.staging.git import is_private_branch


def project(paths) -> tuple[Path, Path]:
    """A repo with a remote, holding every kind of unpushed commit."""
    remote = paths.home / "remote.git"
    remote.mkdir()
    git(remote, "init", "-q", "--bare", "-b", "main")
    repo = make_repo(paths.repo_root.parent / "proj")
    commit(repo, "base")
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")
    # A remote on this PC doesn't count as elsewhere, so it's given an address that does.
    git(repo, "remote", "set-url", "origin", "https://example.invalid/r")
    return repo, remote


def test_bundle_holds_all_unpushed_work(paths, stage, tmp_path):
    repo, remote = project(paths)
    git(repo, "checkout", "-q", "-b", "feature")
    wanted = [commit(repo, "pushed-feature")]
    git(repo, "push", "-q", str(remote), "feature")
    git(repo, "checkout", "-q", "main")
    detached = tmp_path / "detached"
    git(repo, "worktree", "add", "-q", "--detach", str(detached))
    wanted.append(commit(detached, "detached-work"))
    for text in ("one", "two"):
        (repo / "base").write_text(text, encoding="utf-8")
        git(repo, "stash", "push", "-q")
    wanted += git(repo, "log", "-g", "--format=%H", "refs/stash").split()
    (repo / "base").write_text("dirty", encoding="utf-8")
    (repo / "new file").write_text("untracked", encoding="utf-8")
    (detached / ".scratch").mkdir()

    staging = stage()

    assert not staging.problems
    bundle = paths.staging / "git" / "proj.bundle"
    copy = tmp_path / "copy"
    git(tmp_path, "clone", "-q", str(remote), str(copy))
    git(copy, "fetch", "-q", str(bundle), "refs/*:refs/restored/*")
    for sha in wanted:
        git(copy, "cat-file", "-e", f"{sha}^{{commit}}")
    assert {repo / "base", repo / "new file", detached / ".scratch"} <= set(staging.roots)
    record = json.loads((paths.staging / "git" / "proj.json").read_text(encoding="utf-8"))
    assert len(record["worktrees"]) == 2 and record["default_sha"]


def test_no_remote_gives_everything_and_nothing_new_gives_no_bundle(paths, stage, tmp_path):
    project(paths)  # fully pushed
    alone = make_repo(paths.repo_root.parent / "alone")
    sha = commit(alone, "only")

    assert not stage().problems

    assert not (paths.staging / "git" / "proj.bundle").exists()
    copy = make_repo(tmp_path / "copy")
    git(copy, "fetch", "-q", str(paths.staging / "git" / "alone.bundle"), "refs/*:refs/restored/*")
    git(copy, "cat-file", "-e", sha)


def files_under(folder: Path) -> dict[str, tuple[int, bytes]]:
    return {
        str(path): (path.stat().st_mtime_ns, path.read_bytes())
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_source_repo_is_untouched(paths, stage):
    repo, _ = project(paths)
    commit(repo, "local")
    os.utime(repo / "base", ns=(1, 1))  # stat-dirty: git would like to refresh its index
    before = files_under(repo / ".git")

    assert not stage().problems

    assert files_under(repo / ".git") == before


def test_repo_without_commits_gives_its_files(paths, stage):
    repo = make_repo(paths.repo_root.parent / "young")
    (repo / "staged").write_text("s", encoding="utf-8")
    git(repo, "add", "staged")
    (repo / "loose").write_text("l", encoding="utf-8")

    staging = stage()

    assert not staging.problems
    assert {repo / "staged", repo / "loose"} <= set(staging.roots)


def test_broken_repo_is_a_named_problem(paths, stage):
    (paths.repo_root.parent / "broken" / ".git").mkdir(parents=True)
    fine = make_repo(paths.repo_root.parent / "fine")
    (fine / "loose").write_text("l", encoding="utf-8")

    staging = stage()

    assert any(problem.startswith("git:broken") for problem in staging.problems)
    assert fine / "loose" in staging.roots


def test_a_private_jobs_branch_and_files_are_never_backed_up(paths, stage, tmp_path):
    """tools/sessions private mode: its worktree, branch and stashes stay on this PC."""
    repo, remote = project(paths)
    name = "private-s-1a2b3c4d"
    private = tmp_path / name
    git(repo, "worktree", "add", "-q", "-b", f"mgr/{name}", str(private))
    (private / "base").write_text("stashed", encoding="utf-8")
    git(private, "stash", "push", "-q")
    stashed = git(repo, "rev-parse", "refs/stash")
    committed = commit(private, "private-work")
    (private / "notes").write_text("untracked", encoding="utf-8")
    wanted = commit(repo, "ordinary-work")

    staging = stage()

    assert not staging.problems
    assert private not in staging.roots and private / "notes" not in set(staging.roots)
    copy = tmp_path / "copy"
    git(tmp_path, "clone", "-q", str(remote), str(copy))
    git(copy, "fetch", "-q", str(paths.staging / "git" / "proj.bundle"), "refs/*:refs/restored/*")
    git(copy, "cat-file", "-e", f"{wanted}^{{commit}}")
    held = git(copy, "rev-list", "--all").split()
    assert committed not in held and stashed not in held
    record = (paths.staging / "git" / "proj.json").read_text(encoding="utf-8")
    assert name not in record


@pytest.mark.parametrize(
    ("ref", "is_private"),
    [
        ("refs/heads/mgr/private-s-1a2b3c4d", True),
        ("refs/remotes/origin/mgr/private-s-1a2b3c4d", True),
        ("refs/heads/mgr/private-s-1a2b3c4d-3fa9c1", False),
        ("refs/heads/mgr/private-s-x-3fa9c1", False),
        ("refs/heads/old/mgr/private-s-1a2b3c4d", False),
    ],
)
def test_only_a_private_jobs_whole_ref_name_is_private(ref, is_private):
    assert is_private_branch(ref) is is_private


def test_an_ordinary_stash_that_quotes_a_private_branch_is_kept(paths, stage, tmp_path):
    repo, remote = project(paths)
    git(repo, "commit", "-q", "--allow-empty", "-m", "Merge branch 'mgr/private-s-1a2b3c4d'")
    (repo / "base").write_text("stashed", encoding="utf-8")
    git(repo, "stash", "push", "-q")
    stashed = git(repo, "rev-parse", "refs/stash")

    assert not stage().problems

    copy = tmp_path / "copy"
    git(tmp_path, "clone", "-q", str(remote), str(copy))
    git(copy, "fetch", "-q", str(paths.staging / "git" / "proj.bundle"), "refs/*:refs/restored/*")
    git(copy, "cat-file", "-e", f"{stashed}^{{commit}}")


def test_the_main_checkout_is_backed_up_whatever_branch_it_is_on(paths, stage):
    repo, _ = project(paths)
    git(repo, "checkout", "-q", "-b", "mgr/private-s-1a2b3c4d")
    (repo / "notes").write_text("untracked", encoding="utf-8")

    staging = stage()

    assert not staging.problems
    assert repo / "notes" in set(staging.roots)


def test_a_private_stash_under_another_message_is_still_left_out(paths, stage, tmp_path):
    """`git stash store -m` renames the reflog entry; the commit's subject still says where
    it was made."""
    repo, remote = project(paths)
    private = tmp_path / "private-s-1a2b3c4d"
    git(repo, "worktree", "add", "-q", "-b", "mgr/private-s-1a2b3c4d", str(private))
    (private / "base").write_text("private words", encoding="utf-8")
    stashed = git(private, "stash", "create")
    git(repo, "stash", "store", "-m", "kept for later", stashed)
    commit(repo, "ordinary-work")  # So there is a bundle to look in.

    assert not stage().problems

    copy = tmp_path / "copy"
    git(tmp_path, "clone", "-q", str(remote), str(copy))
    git(copy, "fetch", "-q", str(paths.staging / "git" / "proj.bundle"), "refs/*:refs/restored/*")
    assert stashed not in git(copy, "rev-list", "--all").split()
