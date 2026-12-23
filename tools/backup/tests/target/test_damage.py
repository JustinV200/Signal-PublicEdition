"""Damage on the target is found, and a download that goes wrong is never taken for it."""

from datetime import UTC, datetime, timedelta

import pytest

from signal_backup.errors import BackupError, TargetError
from signal_backup.target import delete_extras, fetch_repo, mirror_up, read_back

NOW = datetime(2026, 12, 22, 3, tzinfo=UTC)
ALL = 10**9


def opens():
    """Stands in for restic opening the local repo."""


def flip_byte(path):
    data = bytearray(path.read_bytes())
    data[0] ^= 1
    path.write_bytes(bytes(data))


def spoil_downloads(monkeypatch, target, times, how):
    """Make the next `times` download calls give `how(data)`, with no error."""
    real, left = target.download, [times]

    def download(kind, names, into):
        real(kind, names, into)
        if left[0]:
            left[0] -= 1
            for name in names:
                (into / name).write_bytes(how((into / name).read_bytes()))

    monkeypatch.setattr(target, "download", download)


def cut(data):
    return data[: len(data) // 2]


@pytest.mark.parametrize("kind", ["keys", "index", "snapshots"])
def test_a_file_damaged_after_it_was_read_is_found_within_a_week(kind, repo, remote, tmp_path):
    for _ in range(12):
        repo.snapshot()
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    seen = read_back(repo.path, remote.target, {}, ALL, tmp_path / "tmp", NOW)
    bad = sorted((remote.pc / kind).iterdir())[-1]
    flip_byte(bad)
    runs = 1 if kind == "keys" else 7
    with pytest.raises(TargetError, match="was removed"):
        for day in range(1, runs + 1):
            now = NOW + timedelta(days=day)
            seen = read_back(repo.path, remote.target, seen, 1, tmp_path / "tmp", now)
    # The run drops what was sent again from `seen`, so it's read at once.
    report = mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    assert report.sent == {bad.name}


@pytest.mark.parametrize("how", [cut, lambda data: b"?" + data[1:]], ids=["short", "changed"])
def test_one_bad_download_removes_nothing(how, repo, remote, tmp_path, monkeypatch):
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    before = remote.files()
    removed = []
    monkeypatch.setattr(remote.target, "remove", lambda kind, names: removed.append(names))
    spoil_downloads(monkeypatch, remote.target, 1, how)
    assert mirror_up(repo.path, remote.target, tmp_path / "tmp", opens).uploaded == 0
    spoil_downloads(monkeypatch, remote.target, 1, how)
    read_back(repo.path, remote.target, {}, ALL, tmp_path / "tmp", NOW)
    assert removed == [] and remote.files() == before


def test_downloads_that_are_always_short_change_nothing(repo, make_remote, tmp_path):
    remote = make_remote("proton")
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    before = remote.files()
    for run in (
        lambda: mirror_up(repo.path, remote.target, tmp_path / "tmp", opens),
        lambda: read_back(repo.path, remote.target, {}, ALL, tmp_path / "tmp", NOW),
    ):
        remote.control(short_downloads=99)
        with pytest.raises(TargetError, match="can't be read reliably"):
            run()
        assert remote.files() == before
        assert not [call for call in remote.calls() if call[1] == "trash"]


def test_a_folder_config_is_replaced_without_ever_being_gone(
    repo, make_remote, tmp_path, monkeypatch
):
    remote = make_remote("folder")
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    flip_byte(remote.pc / "config")
    damaged = (remote.pc / "config").read_bytes()

    def refuse(files):
        raise TargetError("refused")

    monkeypatch.setattr(remote.target, "upload", refuse)
    with pytest.raises(TargetError, match="isn't what was sent"):
        mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    assert (remote.pc / "config").read_bytes() == damaged


def test_config_is_read_back_after_it_is_sent(repo, remote, tmp_path, monkeypatch):
    real = remote.target.upload

    def upload(files):
        real(files)
        if files[0].kind == "config":
            flip_byte(remote.pc / "config")  # the same size, so the listing can't tell

    monkeypatch.setattr(remote.target, "upload", upload)
    with pytest.raises(TargetError, match="isn't what was sent"):
        mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    assert list(remote.files()) == ["config"]


@pytest.mark.parametrize("kind", ["keys", "index", "snapshots"])
def test_nothing_is_deleted_while_a_file_that_stays_is_damaged(kind, repo, remote, tmp_path):
    old = repo.snapshot()
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    for old_kind, name in old.items():
        repo.file(old_kind, name).unlink()
    report = mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    flip_byte(remote.pc / kind / next((repo.path / kind).iterdir()).name)
    with pytest.raises(BackupError, match="was removed"):
        delete_extras(repo.path, remote.target, report, {old["snapshots"]})
    assert {f"{k}/{n}" if k != "data" else f"data/{n}" for k, n in old.items()} <= set(
        remote.files()
    )


def test_a_resumed_fetch_drops_what_the_target_no_longer_has(repo, remote, tmp_path):
    old = repo.snapshot()
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    into = tmp_path / "fetched"
    fetch_repo(remote.target, into)
    for kind, name in old.items():
        remote.target.remove(kind, [name])
    fetch_repo(remote.target, into)
    names = {path.name for path in into.rglob("*") if path.is_file()}
    assert not names & set(old.values())
    assert len(names) == len(remote.files())
