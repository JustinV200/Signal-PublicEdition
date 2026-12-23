"""Random runs of the mirror against a target that crashes, loses, cuts and changes files."""

import pytest
from target.memory_repo import CONFIG
from target.mirror_world import Crash, World

from signal_backup import engine
from signal_backup.engine import KINDS
from signal_backup.errors import BackupError, NotFinished, TargetError

SEEDS = 300
STEPS = 40
# Runs within which every index and snapshot file is read again.
CYCLE = 7


@pytest.fixture(autouse=True)
def in_memory_repo(monkeypatch):
    monkeypatch.setattr(engine, "scan_repo", lambda repo: repo.scan())


def test_random_runs_keep_the_rules():
    passed = deleted = 0
    for seed in range(SEEDS):
        world = World(seed)
        world.target.odds = 0.05
        world.target.overwrites = bool(seed % 2)
        try:
            for _ in range(STEPS):
                world.step()
        except BaseException:
            print(f"failing seed {seed}")
            raise
        passed += world.passed
        deleted += world.deleted
    # The runs must get far enough to mean something.
    assert passed > SEEDS and deleted > SEEDS


def test_a_target_restic_cannot_open_does_not_stay_good():
    worst = broken = 0
    for seed in range(SEEDS):
        world = World(seed)
        world.target.overwrites = bool(seed % 2)
        for _ in range(world.rng.randrange(2, 30)):
            world.local.add_snapshot()
        world.nightly()
        streak = 0
        for night in range(3 * CYCLE):
            if world.rng.random() < 0.5:
                world.local.add_snapshot()
            if world.rng.random() < 0.2:
                world.local.retention(world.forgotten)
            if night == 2 or world.rng.random() < 0.05:
                world.target.damage(world.target.files)
            try:
                world.nightly()
                world.delete()
            except BackupError:
                streak = 0
                continue
            streak = 0 if world.opens_target() else streak + 1
            broken += streak == 1
            worst = max(worst, streak)
        assert worst <= CYCLE, f"failing seed {seed}: good for {worst} runs while unopenable"
    assert broken > SEEDS // 4  # damage that passed a night is what this is about


def test_crash_at_every_operation():
    crash_at, crashed = 0, True
    while crashed:
        crash_at += 1
        world = World(1)
        for _ in range(3):
            world.local.add_snapshot()
        world.mirror()
        world.local.add_snapshot()
        world.local.retention(world.forgotten)
        world.target.files[CONFIG] = b"cut"  # so the config is replaced under the crash too
        world.target.ops, world.target.crash_at = 0, crash_at
        try:
            world.mirror()
            world.delete()
            crashed = False
        except Crash:
            world.report = None
        world.check_claim()
        world.target.crash_at = 0
        world.mirror()
        world.delete()
        assert world.target.files == world.local.files, f"after a crash at {crash_at}"
    assert crash_at > 15


def test_an_empty_target_and_refused_uploads():
    world = World(2)
    world.local.add_snapshot()
    world.mirror()
    assert world.target.files == world.local.files
    world.local.add_snapshot()
    world.local.retention(world.forgotten)
    before = dict(world.target.files)
    world.target.upload = lambda files: (_ for _ in ()).throw(TargetError("refused"))
    with pytest.raises(TargetError, match="didn't reach the target: refused"):
        world.mirror()
    world.delete()
    assert world.target.files == before


def test_a_repo_that_could_not_be_asked_is_not_called_damaged():
    world = World(2)
    world.local.add_snapshot()

    def locked():
        raise NotFinished("locked")

    world.opens_repo = locked
    with pytest.raises(NotFinished):
        world.mirror()
    assert not world.target.files


def test_a_snapshot_that_would_not_delete_keeps_its_files():
    world = World(4)
    for _ in range(4):
        world.local.add_snapshot()
    world.mirror()
    world.local.retention(world.forgotten)
    assert world.forgotten
    world.mirror()
    before = dict(world.target.files)
    world.target.remove = lambda kind, names: None  # says yes, does nothing
    with pytest.raises(TargetError, match="didn't delete"):
        world.delete()
    assert world.target.files == before


def test_kinds_are_uploaded_snapshots_last():
    world = World(3)
    for _ in range(3):
        world.local.add_snapshot()
    sent = []
    upload = world.target.upload
    world.target.upload = lambda files: (sent.append(files[0].kind), upload(files))
    world.mirror()
    assert sent == list(KINDS)
