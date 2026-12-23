"""A good remote file is never removed or replaced on the word of a damaged or unknown repo."""

from datetime import UTC, datetime, timedelta

import pytest

from signal_backup.errors import BackupError, LocalDamage, TargetError, TargetMismatch
from signal_backup.target import (
    delete_extras,
    fetch_repo,
    mirror_up,
    read_back,
    read_back_bytes,
)

NOW = datetime(2026, 12, 22, 3, tzinfo=UTC)
ALL = 10**9


def opens():
    """Stands in for restic opening the local repo."""


def flip_byte(path):
    data = bytearray(path.read_bytes())
    data[0] ^= 1
    path.write_bytes(bytes(data))


def cut_short(path):
    path.write_bytes(path.read_bytes()[:5])


@pytest.mark.parametrize("damage", [flip_byte, cut_short])
def test_damaged_local_file_never_removes_the_remote_one(damage, repo, remote, tmp_path):
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    before = remote.files()
    for path in (repo.path / "data").glob("*/*"):
        damage(path)
    new = repo.snapshot()
    if damage is cut_short:
        # The size differs, so it would be sent: nothing at all changes, the new files included.
        with pytest.raises(LocalDamage, match="backup adopt"):
            mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
        assert remote.files() == before
        # The new files never got there, so there is nothing of theirs to read back.
        for kind, name in new.items():
            repo.file(kind, name).unlink()
    else:
        mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
        assert f"snapshots/{new['snapshots']}" in remote.files()
    read_back(repo.path, remote.target, {}, ALL, tmp_path / "tmp", NOW)
    assert before.items() <= remote.files().items()


def test_damaged_here_and_there_removes_nothing(repo, remote, tmp_path):
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    local = next((repo.path / "data").glob("*/*"))
    flip_byte(local)
    flip_byte(remote.pc / "data" / local.name)
    before = remote.files()
    with pytest.raises(LocalDamage):
        read_back(repo.path, remote.target, {}, ALL, tmp_path / "tmp", NOW)
    assert remote.files() == before


def test_damaged_file_and_an_empty_target_sends_nothing(repo, remote, tmp_path):
    flip_byte(next((repo.path / "snapshots").iterdir()))
    with pytest.raises(LocalDamage):
        mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    assert remote.files() == {}


@pytest.mark.parametrize("config_missing", [False, True])
def test_other_repo_is_never_touched(config_missing, repo, make_repo, remote, tmp_path):
    other = make_repo("other")
    other.snapshot()
    mirror_up(other.path, remote.target, tmp_path / "tmp", opens)
    if config_missing:
        (remote.pc / "config").unlink()
    before = remote.files()
    with pytest.raises(TargetMismatch):
        mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    assert remote.files() == before


def test_unknown_remote_snapshot_stops_all_deletes(repo, remote, tmp_path):
    lost = repo.snapshot()
    gone = repo.snapshot()
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    for kind, name in (*lost.items(), *gone.items()):
        repo.file(kind, name).unlink()
    report = mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    before = remote.files()
    with pytest.raises(TargetError, match="1 snapshots this PC doesn't know"):
        delete_extras(repo.path, remote.target, report, {gone["snapshots"]})
    assert remote.files() == before


def test_delete_needs_the_repo_it_was_mirrored_from(repo, remote, tmp_path):
    report = mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    # Repacked since: the new files aren't on the target yet, so the old ones must stay.
    for path in (repo.path / "data").glob("*/*"):
        path.unlink()
    repo.add("data")
    before = remote.files()
    with pytest.raises(TargetError, match="changed"):
        delete_extras(repo.path, remote.target, report, set())
    assert remote.files() == before


def test_short_listing_deletes_nothing(repo, make_remote, tmp_path):
    remote = make_remote("proton")
    old = repo.snapshot()
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    for kind, name in old.items():
        repo.file(kind, name).unlink()
    report = mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    before = remote.files()
    remote.control(short_listing=True)
    with pytest.raises(TargetError, match="nothing was deleted"):
        delete_extras(repo.path, remote.target, report, {old["snapshots"]})
    assert remote.files() == before


def test_readback_catches_a_changed_file(repo, remote, tmp_path):
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    # A tiny budget still reads the keys, every snapshot and index, and one data file.
    seen = read_back(repo.path, remote.target, {}, 1, tmp_path / "tmp", NOW)
    assert len(seen) == 6
    later = NOW + timedelta(days=1)
    seen = read_back(repo.path, remote.target, seen, 1, tmp_path / "tmp", later)
    assert len(seen) == 7
    done, total = read_back_bytes(repo.path, seen)
    assert done == total > 0
    assert list((tmp_path / "tmp").rglob("*")) == []

    # The next run takes the data file read longest ago.
    oldest = min((n for n in seen if (repo.path / "data" / n[:2] / n).is_file()), key=seen.get)
    flip_byte(remote.pc / "data" / oldest)
    with pytest.raises(TargetError, match="was removed"):
        read_back(repo.path, remote.target, seen, 1, tmp_path / "tmp", later)
    assert f"data/{oldest}" not in remote.files()
    assert mirror_up(repo.path, remote.target, tmp_path / "tmp", opens).uploaded == 1
    assert remote.files()[f"data/{oldest}"] == repo.file("data", oldest).read_bytes()


def test_fetch_resumes(repo, remote, tmp_path):
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    into = tmp_path / "fetched"
    bad = next((remote.pc / "snapshots").iterdir())
    good = bad.read_bytes()
    flip_byte(bad)
    with pytest.raises(TargetError, match="doesn't match its name"):
        fetch_repo(remote.target, into)
    assert not (into / "snapshots" / bad.name).exists()
    bad.write_bytes(good)
    # A file cut short by an earlier crash is fetched again.
    cut_short(next((into / "data").glob("*/*")))
    fetch_repo(remote.target, into)
    for path in repo.path.rglob("*"):
        if path.is_file():
            assert (into / path.relative_to(repo.path)).read_bytes() == path.read_bytes()
    assert (into / "locks").is_dir() and not (into / "fetching").exists()


@pytest.mark.parametrize("data_there", [True, False])
def test_a_cut_config_recovers_on_the_next_run(data_there, repo, remote, tmp_path):
    if data_there:
        mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    (remote.pc / "config").write_bytes((repo.path / "config").read_bytes()[:5])
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    assert (remote.pc / "config").read_bytes() == (repo.path / "config").read_bytes()


def test_a_damaged_local_config_changes_nothing(repo, remote, tmp_path):
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    before = remote.files()
    flip_byte(repo.path / "config")
    repo.snapshot()

    def does_not_open():
        raise BackupError("restic can't open the repo")

    with pytest.raises(LocalDamage, match="backup adopt"):
        mirror_up(repo.path, remote.target, tmp_path / "tmp", does_not_open)
    assert remote.files() == before
