"""The run, adopt and restore with the real restic."""

import shutil
from argparse import Namespace

import pytest
from support.pc import tree, write
from support.proton import FAKE, use_fake_proton

from signal_backup.errors import BackupError, WrongKey
from signal_backup.parts import pc_id
from signal_backup.restore import Options, job, run_restore, source
from signal_backup.run.admin import adopt, setup
from signal_backup.run.retention import apply_retention
from signal_backup.run.status import read_status
from signal_backup.staging import build as staging_build
from signal_backup.target import open_target

pytestmark = pytest.mark.needs_restic
ADOPT = Namespace(key_file=None)


def _restored_note(paths) -> str:
    out = sorted(paths.restored_dir.iterdir())[-1]
    return (out / "signal" / "life" / "notes.md").read_text(encoding="utf-8")


def _quiet(line):
    pass


@pytest.mark.parametrize("cut_at", ["config", "keys", "data", "index", "snapshots", "swap"])
def test_crash_during_adopt_keeps_the_target_history(world, monkeypatch, cut_at):
    assert world.run().result == "good"
    write(world.paths.repo_root / "life" / "notes.md", "second")
    assert world.run().result == "good"
    history = world.remote_snapshots()
    named: set[str] = set()  # what retention dropped from here on
    forget = world.restic.forget

    def spy(ids):
        named.update(ids)
        forget(ids)

    monkeypatch.setattr(world.restic, "forget", spy)
    world.paths.repo.rename(world.paths.state_dir / "lost")
    real_download, real_rename = world.target.download.__func__, adopt.os.rename

    def download(self, kind, names, into):
        if kind == cut_at:
            raise KeyboardInterrupt
        real_download(self, kind, names, into)

    def rename(source, target):
        if cut_at == "swap":
            raise KeyboardInterrupt
        real_rename(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(type(world.target), "download", download)
        patch.setattr(adopt.os, "rename", rename)
        with pytest.raises(KeyboardInterrupt):
            adopt.adopt(world.paths, ADOPT)

    assert world.run().result == "failed"  # a run never makes a repo of its own
    adopt.adopt(world.paths, ADOPT)
    for text in ("third", "fourth"):
        write(world.paths.repo_root / "life" / "notes.md", text)
        assert world.run().result == "good"
        assert history - world.remote_snapshots() - named == set()


def test_newest_is_by_number_not_date(world):
    paths, restic = world.paths, world.restic
    # A first snapshot from a clock set to 2031.
    old = write(paths.state_dir / "old.txt", "from the future")
    restic._runner.run(
        ["backup", "--time", "2031-01-01 03:00:00", "--host", pc_id(paths.home)]
        + ["--tag", "nightly", "--tag", "seq-1", str(old)],
        300,
    )
    write(paths.repo_root / "tools" / "rooms" / ".state" / "identity.moved.json", "moved")
    assert world.run().result == "good"
    assert [s.seq for s in restic.snapshots()] == [1, 2]

    run_restore(paths, Options(), say=_quiet)
    assert _restored_note(paths) == "first"
    with source.open_source(paths, from_target=False, pc=None, key_file=None, keep=False) as repo:
        assert job.choose(repo, None).rooms_moved

    for day in range(3):
        write(paths.repo_root / "life" / "notes.md", f"day {day}")
        assert world.run().result == "good"
    apply_retention(paths, restic)
    assert max(s.seq for s in restic.snapshots()) == 5


def test_partial_never_replaces_a_nightly(world, monkeypatch):
    assert world.run().result == "good"
    good_at = read_status(world.paths)["last_good_at"]
    write(world.paths.repo_root / "life" / "notes.md", "since")
    write(world.paths.repo_root / "data.db", "SQLite format 3\x00" + "torn" * 40)

    assert world.run().result == "partial"
    said = []
    run_restore(world.paths, Options(), say=said.append)

    assert _restored_note(world.paths) == "first"
    assert any("newer backup" in line for line in said)
    status = read_status(world.paths)
    assert status["last_good_at"] == good_at and status["last_partial_at"] > good_at
    assert {s.tags[0] for s in world.restic.snapshots()} >= {"nightly"}


def test_the_whole_state_folder_lost(world, tmp_path):
    """Only the target and the user's copy of the key are left."""
    paths = world.paths
    assert world.run().result == "good"
    copy = write(tmp_path / "my copy.txt", paths.key_file.read_text(encoding="ascii"))
    wrong = write(tmp_path / "wrong.txt", "B" * 32)
    shutil.rmtree(paths.state_dir)

    with pytest.raises(BackupError, match="backup adopt"):
        setup.init(paths, Namespace())  # no new repo beside the backup
    assert not paths.key_file.exists() and not paths.repo.exists()
    with pytest.raises(WrongKey):
        adopt.adopt(paths, Namespace(key_file=str(wrong)))
    assert not paths.key_file.exists() and not paths.repo.exists()

    adopt.adopt(paths, Namespace(key_file=str(copy)))

    run_restore(paths, Options(), say=_quiet)
    assert _restored_note(paths) == "first"
    assert world.run().result == "good"


@pytest.mark.parametrize("kind", ["folder", "proton"])
def test_back_up_and_restore_from_the_target(world, kind, monkeypatch, tmp_path):
    paths = world.paths
    if kind == "proton":
        _use_fake_proton(world, monkeypatch, tmp_path)
    life = paths.repo_root / "life"
    write(life / "a $b [c] é.md", "odd name")
    assert world.run().result == "good"
    write(life / "notes.md", "second")
    write(life / "more.md", "more")
    assert world.run().result == "good"
    expected = tree(life)
    paths.repo.rename(paths.state_dir / "lost")

    run_restore(paths, Options(from_target=True), say=_quiet)

    [out] = paths.restored_dir.iterdir()
    assert tree(out / "signal" / "life") == expected
    assert not list(paths.fetched_dir.iterdir())


def _use_fake_proton(world, monkeypatch, tmp_path):
    """Point the run and the restore at the fake Proton CLI."""
    use_fake_proton(monkeypatch, tmp_path)
    world.target = open_target("proton", "/my-files", pc_id(world.paths.home), FAKE)
    world.target.prepare("test-pc")
    monkeypatch.setattr(
        source, "pick_target", lambda paths, pc, command: (world.target, "mine", "")
    )


def test_a_wide_snapshot_still_restores_after_the_change(world, monkeypatch):
    paths = world.paths
    picture = write(paths.repo_root / ".scratch" / "shot.png", "pixels")
    with monkeypatch.context() as patch:
        patch.setattr(staging_build, "lean_patterns", lambda *args: [])
        assert world.run().result == "good"
    write(paths.repo_root / "life" / "notes.md", "second")

    assert world.run().result == "good"

    assert not [w for w in read_status(paths)["warnings"] if "same drive" not in w]
    wide, lean = (snapshot.id for snapshot in world.restic.snapshots())
    for snapshot, kept in ((wide, True), (lean, False)):
        assert run_restore(paths, Options(snapshot=snapshot), say=_quiet) == 0
        out = max(paths.restored_dir.iterdir(), key=lambda folder: folder.stat().st_mtime_ns)
        assert (out / "signal" / picture.relative_to(paths.repo_root)).exists() is kept
        shutil.rmtree(out)
