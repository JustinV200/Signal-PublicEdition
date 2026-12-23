"""When a run is good, partial or failed, and what status.json then says."""

import shutil

import pytest
from support.pc import write

from signal_backup.engine import repo_path
from signal_backup.run import exit_code, job, tidy, try_lock
from signal_backup.run import snapshot as snapshot_step
from signal_backup.run.status import read_state


def _missed(pc, monkeypatch):
    pc.restic.missing = ("C:/locked.bin",)


def _torn_database(pc, monkeypatch):
    write(pc.paths.repo_root / "data.db", "SQLite format 3\x00" + "torn" * 40)


def _no_target(pc, monkeypatch):
    pc.target = None


def _unplugged(pc, monkeypatch):
    shutil.rmtree(pc.drive)


def _fails(method):
    return lambda pc, monkeypatch: setattr(pc.restic, "fail", method)


def _no_key(pc, monkeypatch):
    pc.paths.key_file.unlink()


def _no_repo(pc, monkeypatch):
    shutil.rmtree(pc.paths.repo)


def _full_disk(pc, monkeypatch):
    usage = shutil.disk_usage(pc.paths.home)._replace(free=1_000_000_000)
    monkeypatch.setattr(snapshot_step.shutil, "disk_usage", lambda path: usage)


def _damaged_readback(pc, monkeypatch):
    original = pc.target.download

    def download(kind, names, into):
        original(kind, names, into)
        if kind == "data":
            for name in names:
                (into / name).write_bytes(b"changed on the drive")

    monkeypatch.setattr(pc.target, "download", download)


@pytest.mark.parametrize(
    "fault, result, code, words",
    [
        (None, "good", 0, ""),
        (_missed, "partial", 3, "C:/locked.bin"),
        (_torn_database, "partial", 3, "couldn't copy the database"),
        (_no_target, "failed", 1, "no backup target"),
        (_unplugged, "failed", 1, "drive plugged in"),
        (_fails("backup"), "failed", 1, "restic backup failed"),
        (_fails("check"), "failed", 1, "restic check failed"),
        (_no_key, "failed", 1, "key is missing"),
        (_no_repo, "failed", 1, "backup adopt"),
        (_full_disk, "failed", 1, "free space"),
        (_damaged_readback, "failed", 1, "was damaged"),
    ],
)
def test_run_results(pc, monkeypatch, fault, result, code, words):
    if fault:
        fault(pc, monkeypatch)

    outcome = pc.run()

    assert (outcome.result, exit_code(outcome, False)) == (result, code), outcome.words
    status = pc.status
    now = pc.now.isoformat()
    assert status["last_try_at"] == now
    assert status["last_good_at"] == (now if result == "good" else None)
    assert status["last_partial_at"] == (now if result == "partial" else None)
    assert words in status["last_error"]
    assert bool(status["last_error"]) == (result != "good")


def test_unread_file_waits_for_the_next_night_and_still_tidies(pc):
    pc.restic.keep = 1
    pc.run()
    first = pc.remote_snapshots()
    pc.later(days=1)
    pc.run()
    pc.restic.missing = ("locked",)
    pc.later(days=1)

    assert pc.run(if_due=True).result == "partial"
    pc.later(hours=1)
    assert pc.run(if_due=True).result == "skipped"
    assert pc.restic.backups == 3
    # Retention dropped the first night here and on the drive.
    assert not first & pc.remote_snapshots()
    assert len(pc.remote_snapshots()) == 2
    pc.later(days=1)
    assert pc.run(if_due=True).result == "partial"


def test_target_failure_retries_without_a_new_snapshot(pc):
    away = pc.drive.with_name("unplugged")
    pc.drive.rename(away)
    assert pc.run(if_due=True).result == "failed"
    taken_at = pc.now.isoformat()
    away.rename(pc.drive)
    pc.later(hours=1)

    assert pc.run(if_due=True).result == "good"
    assert pc.restic.backups == 1
    assert pc.status["last_good_at"] == taken_at
    [snapshot] = pc.restic.snapshots()
    assert repo_path(pc.paths.repo, "snapshots", snapshot.id).name in pc.remote_snapshots()


@pytest.mark.parametrize("if_due, code", [(False, 4), (True, 0)])
def test_second_run_exits_4_or_quietly_if_due(pc, if_due, code):
    pc.paths.state_dir.mkdir(exist_ok=True)
    with try_lock(pc.paths.lock_file) as is_mine:
        assert is_mine
        outcome = pc.run(if_due)

    assert (outcome.words, exit_code(outcome, if_due)) == ("already running", code)
    assert pc.status["last_try_at"] is None


def test_unknown_snapshots_on_the_target_say_to_adopt(pc):
    pc.run()
    write(pc.drive / "signal-backup" / pc.target_id / "snapshots" / ("a" * 64), "another run's")
    pc.later(days=1)

    assert pc.run().result == "good"

    [warning] = [w for w in pc.status["warnings"] if "tidying" in w]
    assert "doesn't know" in warning and "backup adopt" in warning


def test_a_file_sent_again_is_read_again_that_run(pc):
    pc.run()
    [snapshot] = pc.restic.snapshots()
    there = pc.drive / "signal-backup" / pc.target_id / "snapshots" / snapshot.id
    there.unlink()
    write(pc.paths.readback_file, f'{{"{snapshot.id}": "2000-01-01T00:00:00+00:00"}}')
    pc.later(hours=1)

    assert pc.run().result == "good"

    assert read_state(pc.paths.readback_file)[snapshot.id] == pc.now.isoformat()


def test_a_part_that_is_gone_is_named(pc):
    vault = pc.paths.local_data / "signal-vault"
    write(vault / "logins")
    pc.run()
    shutil.rmtree(vault)
    pc.later(days=1)

    pc.run()

    assert "vault was in the last backup and is gone" in pc.status["warnings"]


def test_growth_is_named(pc):
    write(pc.paths.repo_root / "life" / "old" / "a", "a")
    pc.run()
    write(pc.paths.repo_root / ".scratch" / "sim" / "big", "b" * 5000)
    pc.restic.added_bytes = 7_000_000_000
    pc.later(days=1)

    pc.run()

    [warning] = [w for w in pc.status["warnings"] if "grew" in w]
    assert warning.startswith("this backup grew by 7 GB; mostly ")
    assert str(pc.paths.repo_root / ".scratch" / "sim") in warning
    assert read_state(pc.paths.sizes_file)


def test_leftover_temp_folders_go(pc):
    left = pc.paths.state_dir / "tmpk1lled"
    kept = pc.paths.state_dir / "restored"
    for folder in (left, kept):
        write(folder / "file")

    assert pc.run().result == "good"

    assert not left.exists() and (kept / "file").exists()


@pytest.mark.parametrize("cut_at", ["mark_delivered", "tidy"])
def test_a_kill_late_in_a_run_keeps_its_warnings(pc, tmp_path, monkeypatch, cut_at):
    gone = tmp_path / "not there"
    with pc.paths.settings_file.open("a", encoding="utf-8") as settings:
        settings.write(f"[sources]\nextra_paths = ['{gone}']\n")

    def killed(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(job, cut_at, killed)
    with pytest.raises(KeyboardInterrupt):
        pc.run()

    assert any("not there" in warning for warning in pc.status["warnings"])


def test_over_the_cap_warns_and_keeps_every_snapshot(pc, monkeypatch):
    stored = 1_000
    monkeypatch.setattr(tidy, "stored_bytes", lambda repo: stored)
    settings = pc.paths.settings_file.read_text(encoding="utf-8")
    write(pc.paths.settings_file, f"{settings}[keep]\ncap_gb = 1\n")

    def cap_words() -> list[str]:
        assert pc.run().result == "good"
        pc.later(days=1)
        return [w for w in pc.status["warnings"] if "storage cap" in w]

    assert cap_words() == []
    stored = 800_000_000
    assert "close to" in cap_words()[0]
    stored = 2_000_000_000
    words = cap_words()[0]

    assert "over the storage cap" in words and not any(c.isdigit() for c in words)
    assert len(pc.restic.snapshots()) == 3
