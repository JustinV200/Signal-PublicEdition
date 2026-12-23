"""The real restic: what's in a snapshot, what comes out again and the calls the run makes."""

from pathlib import Path

import pytest
from support.git_repos import commit, git, make_repo

from signal_backup.engine import snapshot_path
from signal_backup.errors import WrongKey

pytestmark = pytest.mark.needs_restic
NAMES = ("with space.txt", "cash$.txt", "list[1].txt", "café.txt")


def test_backup_and_restore_keeps_names_and_bytes(paths, restic, stage, tmp_path):
    folder = paths.repo_root / "odd"
    folder.mkdir()
    for number, name in enumerate(NAMES):
        (folder / name).write_bytes(bytes([number]) * 100)
    staging = stage()

    result = restic.backup(staging.roots, staging.exclude_file, "pc", 4)

    assert result.missing == () and result.added_bytes > 0
    restic.mark_nightly(4)
    [snapshot] = restic.snapshots()
    assert snapshot.seq == 4 and set(snapshot.tags) == {"seq-4", "nightly"}
    restic.check()
    out = tmp_path / "out"
    restic.restore(snapshot.id, snapshot_path(folder), out, [])
    assert {p.name: p.read_bytes() for p in out.iterdir()} == {
        p.name: p.read_bytes() for p in folder.iterdir()
    }
    assert restic.dump(snapshot.id, snapshot_path(folder / "café.txt")) == bytes([3]) * 100
    assert restic.restore_size(snapshot.id) >= 400
    assert [e.path for e in restic.ls(snapshot.id, snapshot_path(folder))].count(
        snapshot_path(folder / "list[1].txt")
    ) == 1
    assert restic.removable("nightly") == []
    restic.unlock()
    restic.prune()
    restic.forget([snapshot.id])
    assert restic.snapshots() == []
    paths.key_file.write_text("B" * 32, encoding="ascii")
    with pytest.raises(WrongKey):
        restic.snapshots()


def test_root_left_out_of_the_snapshot_is_missed(paths, restic):
    folder = paths.repo_root / "data"
    folder.mkdir()
    (folder / "a").write_text("a", encoding="utf-8")
    lone = paths.repo_root / "lone"
    lone.write_text("l", encoding="utf-8")
    listing = paths.home / "exclude.txt"
    listing.write_text("", encoding="utf-8")
    real_run = restic._runner.run

    def drop_the_roots(args, *rest, **options):
        """As if restic had silently skipped them."""
        if args[0] == "backup":
            listed = Path(args[args.index("--files-from-raw") + 1])
            # An exclude reaches a folder passed as a root, but not a file.
            listed.write_bytes(listed.read_bytes().replace(str(lone).encode() + b"\0", b""))
            args = [*args, "--exclude", "data"]
        return real_run(args, *rest, **options)

    restic._runner.run = drop_the_roots

    result = restic.backup([folder, lone], listing, "pc", 1)

    assert set(result.missing) == {str(folder), str(lone)}


def test_scratch_in_a_nested_worktree_is_in_the_snapshot(paths, restic, stage):
    root = make_repo(paths.repo_root)
    (root / ".gitignore").write_text(".scratch/\n.claude/\ntools/\n", encoding="utf-8")
    commit(root, "base")
    nested = root / ".claude" / "worktrees" / "w"
    git(root, "worktree", "add", "-q", str(nested))
    (nested / ".scratch").mkdir()
    (nested / ".scratch" / "plan.md").write_text("p", encoding="utf-8")
    staging = stage()

    result = restic.backup(staging.roots, staging.exclude_file, "pc", 1)

    held = {entry.path for entry in restic.ls(result.snapshot_id)}
    assert snapshot_path(nested / ".scratch" / "plan.md") in held
    assert snapshot_path(paths.staging / "manifest.json") in held
    assert snapshot_path(paths.staging / "git" / "Signal.bundle") in held
    assert not staging.problems and result.missing == ()
