"""The one rule: nothing asked for is left out without its name."""

import json
import os
import sys

import pytest
from support.git_repos import commit, git, make_repo

from signal_backup.engine import snapshot_path
from signal_backup.errors import BackupError
from signal_backup.parts import Excludes
from signal_backup.staging import mark_delivered

CACHE_TAG = "Signature: 8a477f597d28d172789f06886806bc55\n"
posix_only = pytest.mark.skipif(sys.platform == "win32", reason="needs symlinks or file modes")


def put(folder, name="kept.txt", text="x"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8")
    return folder


def configure(paths, **sources):
    lines = [f"{key} = {[str(p) for p in value]!r}" for key, value in sources.items()]
    paths.settings_file.write_text("[sources]\n" + "\n".join(lines), encoding="utf-8")


def snapshot(restic, stage):
    """Stage and back up; gives (staging, missing, snapshot paths of the files held)."""
    staging = stage()
    result = restic.backup(staging.roots, staging.exclude_file, "pc", 1)
    held = {e.path for e in restic.ls(result.snapshot_id) if e.type != "dir"}
    return staging, result.missing, held


@pytest.mark.needs_restic
def test_extra_folder_is_saved_or_named(paths, restic, stage):
    """Markers don't apply to a folder asked for by itself; an exclude above it names it."""
    env = put(paths.home / "env")
    put(env, "pyvenv.cfg")
    put(env / "inner-env" / "lib")
    put(env / "inner-env", "pyvenv.cfg")
    cache = put(paths.home / "cache")
    put(cache, "CACHEDIR.TAG", CACHE_TAG)
    under_venv_name = put(paths.home / ".venv" / "notes")
    under_signal_rule = put(paths.repo_root / "tools" / "audiohub" / "models")
    on_purpose = put(paths.home / "skip" / "me")
    configure(
        paths,
        extra_paths=[env, cache, under_venv_name, under_signal_rule, on_purpose],
        exclude=[paths.home / "skip"],
    )

    staging, missing, held = snapshot(restic, stage)

    assert set(missing) == {str(under_venv_name), str(under_signal_rule)}
    assert not staging.problems
    names = {path.rsplit("/", 2)[-2] + "/" + path.rsplit("/", 1)[-1] for path in held}
    assert {"env/kept.txt", "cache/kept.txt"} <= names
    assert "lib/kept.txt" not in names and "me/kept.txt" not in names


@pytest.mark.needs_restic
def test_changed_git_files_are_saved_or_named(paths, restic, stage):
    """A program's own folders are skipped quietly; a changed tracked file under one is saved."""
    repo = make_repo(paths.repo_root.parent / "proj")
    put(repo, "pyvenv.cfg")  # the checkout itself is a virtualenv
    put(repo / "node_modules", "vendored.js")
    git(repo, "add", "-f", "-A")
    commit(repo, "base")
    put(repo / "node_modules", "vendored.js", "edited by hand")
    put(repo / "node_modules" / "other", "made.js")
    put(repo / "my-env" / "lib")
    put(repo / "my-env", "pyvenv.cfg")
    put(repo, "note.txt")

    staging, missing, held = snapshot(restic, stage)

    assert not missing
    assert snapshot_path(repo / "node_modules" / "vendored.js") in held
    assert repo / "note.txt" in staging.roots and not staging.problems
    assert not any("made.js" in path or "my-env" in path for path in held)


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are a Windows thing")
@pytest.mark.needs_restic
def test_junction_root_is_followed(paths, restic, stage):
    import _winapi

    real = put(paths.home / "elsewhere")
    link = paths.home / "junction"
    _winapi.CreateJunction(str(real), str(link))
    configure(paths, extra_paths=[link])

    _, missing, held = snapshot(restic, stage)

    assert missing == () and any(path.endswith("elsewhere/kept.txt") for path in held)


def test_missing_configured_folder_warns_every_time(paths, stage):
    configure(paths, extra_paths=[paths.home / "typo"], repo_roots=[paths.home / "no-code"])

    first, second = stage().warnings, stage().warnings

    assert first == second and len(first) == 2


def test_gone_part_warns_until_a_snapshot_without_it_is_delivered(paths, stage):
    vault = put(paths.local_data / "signal-vault")
    stage()
    mark_delivered(paths)
    (vault / "kept.txt").unlink()
    vault.rmdir()

    assert any("vault" in word for word in stage().warnings)
    assert any("vault" in word for word in stage().warnings)  # nothing reached the target
    mark_delivered(paths)
    assert not stage().warnings


def test_detached_commit_in_a_folder_that_is_away_is_bundled(paths, stage, tmp_path):
    repo = make_repo(paths.repo_root.parent / "proj")
    commit(repo, "base")
    away = tmp_path / "away"
    git(repo, "worktree", "add", "-q", "--detach", str(away))
    sha = commit(away, "only-here")
    away.rename(tmp_path / "unplugged")

    staging = stage()

    assert not staging.problems
    copy = make_repo(tmp_path / "copy")
    bundle = paths.staging / "git" / "proj.bundle"
    git(copy, "fetch", "-q", str(bundle), "refs/*:refs/restored/*")
    git(copy, "cat-file", "-e", sha)
    record = json.loads((paths.staging / "git" / "proj.json").read_text(encoding="utf-8"))
    assert len(record["worktrees"]) == 2


@pytest.mark.parametrize("url, is_bundled", [("local", True), ("https://example.invalid/x", False)])
def test_only_a_remote_elsewhere_counts(paths, stage, url, is_bundled):
    remote = paths.home / "remote.git"
    put(remote)
    git(remote, "init", "-q", "--bare", "-b", "main")
    repo = make_repo(paths.repo_root.parent / "proj")
    commit(repo, "base")
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")
    if url != "local":
        git(repo, "remote", "set-url", "origin", url)

    stage()

    assert (paths.staging / "git" / "proj.bundle").exists() is is_bundled


@pytest.mark.needs_restic
@pytest.mark.parametrize("with_git", [False, True])
def test_project_that_is_a_virtualenv_keeps_its_own_files(paths, restic, stage, with_git):
    """Inside a tree part: only site-packages goes; bin, lib and the rest may be the owner's."""
    project = put(paths.repo_root / "proj", "pyvenv.cfg")
    put(project, "app.py", "old")
    put(project / "Lib" / "site-packages", "dep.py")
    if with_git:
        make_repo(project)
        git(project, "add", "app.py")
        git(project, "commit", "-q", "-m", "base")
    put(project, "app.py", "edited")
    put(project / "lib", "helpers.py")
    put(project / "bin", "mine.sh")

    staging, missing, held = snapshot(restic, stage)

    names = {path.split("/proj/", 1)[1].lower() for path in held if "/proj/" in path}
    assert not missing and not staging.problems
    assert {"app.py", "lib/helpers.py", "bin/mine.sh"} <= names
    assert not any("dep.py" in name for name in names)


def test_tracked_library_folder_keeps_everything(paths, stage):
    project = put(paths.repo_root / "proj", "pyvenv.cfg")
    put(project / "lib" / "site-packages", "vendored.py")
    make_repo(project)
    git(project, "add", "lib")

    stage()

    assert "site-packages" not in (paths.staging / "exclude.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("why", ["another owner's", "a broken one"])
def test_virtualenv_git_cannot_speak_for_is_kept(tmp_path, monkeypatch, why):
    folder = put(make_repo(tmp_path / "outer") / "env", "pyvenv.cfg")
    put(folder / "lib" / "site-packages", "mine.py")
    if why == "a broken one":
        (folder / ".git").write_text("gitdir: /nowhere", encoding="utf-8")
    else:
        monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    assert Excludes().left_in(folder) == ()


@posix_only
def test_worktree_with_an_odd_name_is_named(paths, stage, tmp_path):
    repo = make_repo(paths.repo_root.parent / "proj")
    commit(repo, "base")
    git(repo, "worktree", "add", "-q", "--detach", str(tmp_path / os.fsdecode(b"wt-\xff")))

    assert any("isn't UTF-8" in p and "wt-" in p for p in stage().problems)


@pytest.mark.parametrize("has_git", [False, True])
def test_cache_tag_at_a_repo_of_ones_own_leaves_nothing_out(paths, stage, has_git):
    folder = put(paths.repo_root / "tagged", "CACHEDIR.TAG", CACHE_TAG)
    if has_git:
        make_repo(folder)

    stage()

    patterns = (paths.staging / "exclude.txt").read_text(encoding="utf-8").splitlines()
    assert (str(folder) in patterns) is not has_git


def test_signals_own_repo_is_found_outside_repo_roots(paths, stage):
    commit(make_repo(paths.repo_root), "base")
    configure(paths, repo_roots=[put(paths.home / "code")])

    stage()

    assert (paths.staging / "git" / "Signal.bundle").exists()


def test_branch_only_on_a_folder_origin_is_bundled(paths, stage, tmp_path):
    remote = paths.home / "remote.git"
    put(remote)
    git(remote, "init", "-q", "--bare", "-b", "main")
    repo = make_repo(paths.repo_root.parent / "proj")
    commit(repo, "base")
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "checkout", "-q", "-b", "feature")
    sha = commit(repo, "there-only")
    git(repo, "push", "-q", "origin", "main", "feature")
    git(repo, "checkout", "-q", "main")
    git(repo, "branch", "-q", "-D", "feature")
    remote.rename(paths.home / "unplugged")

    stage()

    copy = make_repo(tmp_path / "copy")
    git(copy, "fetch", "-q", str(paths.staging / "git" / "proj.bundle"), "refs/*:refs/restored/*")
    git(copy, "cat-file", "-e", sha)


@pytest.mark.parametrize(
    "url, is_bundled",
    [
        (r"C:\gone\r.git", True),
        ("C:/gone/r.git", True),
        ("../gone.git", True),
        ("file:///gone/r.git", True),
        ("example.invalid:r.git", False),
        ("git@example.invalid:x/r.git", False),
        ("ssh://example.invalid/r.git", False),
    ],
)
def test_the_address_says_whether_origin_is_here(paths, stage, url, is_bundled):
    repo = make_repo(paths.repo_root.parent / "proj")
    sha = commit(repo, "base")
    git(repo, "remote", "add", "origin", url)
    git(repo, "update-ref", "refs/remotes/origin/main", sha)

    stage()

    assert (paths.staging / "git" / "proj.bundle").exists() is is_bundled


def test_broken_repo_inside_a_repo_is_a_named_problem(paths, stage):
    outer = make_repo(paths.repo_root.parent / "outer")
    commit(outer, "base")
    (outer / "inner" / ".git").mkdir(parents=True)

    assert any(problem.startswith("git:inner") for problem in stage().problems)


@posix_only
def test_repo_folder_with_an_odd_name_is_named_not_fatal(paths, stage):
    repo = make_repo(paths.repo_root.parent / os.fsdecode(b"bad-\xff"))
    commit(repo, "base")
    put(repo, "loose.txt")

    staging = stage()

    assert any("isn't UTF-8" in p and "bad-" in p for p in staging.problems)
    "".join(map(str, staging.roots)).encode("utf-8")  # what restic is handed


def test_target_inside_a_git_repo_is_refused(paths, stage):
    repo = make_repo(paths.repo_root.parent / "proj")
    (repo / "backups").mkdir()
    paths.settings_file.write_text(f"[target]\npath = '{repo / 'backups'}'", encoding="utf-8")

    with pytest.raises(BackupError, match="overlap"):
        stage()


def test_database_that_cannot_be_copied_is_a_problem(paths, stage):
    state = put(paths.repo_root / "tools" / "x" / ".state")
    (state / "broken.db").write_bytes(b"SQLite format 3\x00" + b"\xff" * 4000)

    assert any("broken.db" in problem for problem in stage().problems)


@posix_only
@pytest.mark.needs_restic
def test_linked_roots_are_followed_and_broken_links_named(paths, restic, stage):
    real = put(paths.home / "elsewhere")
    (paths.home / ".claude").rmdir()
    (paths.home / ".claude").symlink_to(real)
    dangling, loop = paths.home / "dangling", paths.home / "loop"
    dangling.symlink_to(paths.home / "nowhere")
    loop.symlink_to(loop)
    configure(paths, extra_paths=[dangling, loop])

    staging, missing, held = snapshot(restic, stage)

    assert missing == () and any(path.endswith("elsewhere/kept.txt") for path in held)
    assert any(str(dangling) in p for p in staging.problems)
    assert any(str(loop) in p for p in staging.problems)
    manifest = json.loads((paths.staging / "manifest.json").read_text(encoding="utf-8"))
    [claude] = [part for part in manifest["parts"] if part["id"] == "claude"]
    assert claude["resolved_path"] == str(real) and claude["snapshot_path"] == str(real)


@posix_only
@pytest.mark.needs_restic
def test_linked_checkout_is_saved_where_it_leads(paths, restic, stage):
    real = paths.repo_root.parent / "moved"
    paths.repo_root.rename(real)
    paths.repo_root.symlink_to(real)
    put(real / "life")

    staging, missing, held = snapshot(restic, stage)

    assert missing == () and not staging.problems
    assert any(path.endswith("moved/life/kept.txt") for path in held)
    assert any(path.endswith("tools/backup/.state/staging/manifest.json") for path in held)


@posix_only
@pytest.mark.needs_restic
def test_unreadable_folder_and_odd_name_are_named_not_fatal(paths, restic, stage):
    locked = put(paths.repo_root / "locked")
    repo = make_repo(paths.repo_root.parent / "proj")
    with open(os.fsencode(repo) + b"/bad-\xff-name", "wb") as file:
        file.write(b"x")
    locked.chmod(0)
    try:
        staging, missing, _ = snapshot(restic, stage)
    finally:
        locked.chmod(0o700)

    assert any(str(locked) in problem for problem in staging.problems)
    assert any("bad-" in name for name in missing)
