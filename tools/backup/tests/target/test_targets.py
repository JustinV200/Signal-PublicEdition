"""The contract both targets keep, and every way the Proton CLI can misbehave."""

import json

import pytest

from signal_backup import proc
from signal_backup.errors import TargetError
from signal_backup.target import delete_extras, fetch_repo, mirror_up, open_target, proton


def opens():
    """Stands in for restic opening the local repo."""


def local_files(repo) -> dict[str, bytes]:
    return {
        (
            f"data/{p.name}"
            if p.parent.parent.name == "data"
            else p.relative_to(repo.path).as_posix()
        ): p.read_bytes()
        for p in repo.path.rglob("*")
        if p.is_file()
    }


def test_mirror_add_delete_and_fetch(repo, remote, tmp_path):
    report = mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    assert remote.files() == local_files(repo)
    assert report.uploaded == len(local_files(repo))
    assert mirror_up(repo.path, remote.target, tmp_path / "tmp", opens).uploaded == 0

    dropped = repo.snapshot()
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    for kind, name in dropped.items():
        repo.file(kind, name).unlink()
    report = mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    assert delete_extras(repo.path, remote.target, report, {dropped["snapshots"]}) == 3
    assert remote.files() == local_files(repo)

    fetch_repo(remote.target, tmp_path / "fetched")
    fetched = {p.relative_to(tmp_path / "fetched") for p in (tmp_path / "fetched").rglob("*")}
    assert fetched >= {p.relative_to(repo.path) for p in repo.path.rglob("*") if p.is_file()}
    assert remote.target.pcs() == {"0123456789abcdef": "test-pc"}


def test_wrong_sized_remote_file_is_replaced(repo, remote, tmp_path):
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    name = next((remote.pc / "data").iterdir())
    name.write_bytes(name.read_bytes()[:3])
    assert mirror_up(repo.path, remote.target, tmp_path / "tmp", opens).uploaded == 1
    assert remote.files() == local_files(repo)


def test_missing_target_is_an_error_not_empty(tmp_path, repo):
    target = open_target("folder", str(tmp_path / "unplugged"), "0123456789abcdef", None)
    with pytest.raises(TargetError, match="plugged in"):
        mirror_up(repo.path, target, tmp_path / "tmp", opens)
    with pytest.raises(TargetError, match="plugged in"):
        target.prepare("test-pc")
    assert not (tmp_path / "unplugged").exists()


@pytest.mark.parametrize(
    "faults",
    [
        {"signed_out": True},
        {"fail_commands": ["upload"]},
        {"fail_commands": ["list"]},
        {"land_then_fail": True},
        {"drop": True},
        {"cut": True},
        {"unknown_listing": True},
        {"short_listing": True},
        *({"fail_call": n} for n in (1, 6, 7, 8, 9, 12)),
    ],
    ids=str,
)
def test_fake_cli_faults_give_words_or_a_correct_mirror(faults, repo, make_remote, tmp_path):
    remote = make_remote("proton")
    remote.control(**faults)
    try:
        mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    except TargetError as error:
        assert str(error)
    else:
        assert remote.files() == local_files(repo)
    remote.control()
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    assert remote.files() == local_files(repo)


def test_signed_out_says_what_to_do(repo, make_remote, tmp_path):
    remote = make_remote("proton")
    remote.control(signed_out=True)
    with pytest.raises(TargetError, match="backup target sign-in"):
        mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)


def test_removing_never_empties_the_trash(repo, make_remote, tmp_path):
    remote = make_remote("proton")
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    other = remote.home / "drive" / "trash" / "holiday.jpg"
    other.write_bytes(b"not ours")
    name = next(iter(remote.target.list("data")))
    remote.control()

    remote.target.remove("data", [name])

    assert name not in remote.target.list("data")
    assert "delete" not in [call[1] for call in remote.calls()]
    assert remote.target.clear_trash() == 0
    assert other.exists() and not (other.parent / name).exists()


def test_clear_trash_takes_only_this_pcs_files(repo, make_remote, tmp_path, monkeypatch):
    remote = make_remote("proton")
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    trash = remote.home / "drive" / "trash"
    ours = sorted(remote.target.list("data"))
    theirs = {"holiday.jpg": None, "a" * 64: "uid:my-files/photos"}
    for name in theirs:
        (trash / name).write_bytes(b"not ours")
    (trash / "old stuff").mkdir()
    parents = remote.home / "trash-parents.json"
    parents.write_text(json.dumps({k: v for k, v in theirs.items() if v}), encoding="utf-8")
    remote.target.remove("data", ours)
    # Another PC's copy of the same repo has files of the same names.
    shared = f"{ours[0]}~2"
    (trash / shared).write_bytes(b"the other PC's")
    record = json.loads(parents.read_text(encoding="utf-8"))
    record[shared] = "uid:my-files/signal-backup/another/data"
    parents.write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setattr(proton, "_PATHS_PER_CALL", 1)
    remote.control(fail_commands=["delete"])

    assert remote.target.clear_trash() > 0

    assert [call[1] for call in remote.calls()].count("delete") == len(ours) - 1
    remote.control()
    assert remote.target.clear_trash() > 0  # the shared name stays, and still counts
    left = {path.name for path in trash.iterdir()}
    assert left == {*theirs, "old stuff", ours[0], shared}
    (trash / ("b" * 64)).write_bytes(b"no parent")
    with pytest.raises(TargetError, match="looks different"):
        remote.target.clear_trash()


def test_an_owners_trashed_config_survives_a_config_repair(repo, make_remote, tmp_path):
    remote = make_remote("proton")
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    theirs = remote.home / "drive" / "trash" / "config"
    theirs.write_bytes(b"their own file")
    (remote.pc / "config").write_bytes(b"cut")
    remote.control()
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    assert theirs.read_bytes() == b"their own file"
    assert (theirs.parent / "config~2").read_bytes() == b"cut"
    assert "delete" not in [call[1] for call in remote.calls()]


def test_listings_with_odd_names(repo, make_remote, tmp_path):
    remote = make_remote("proton")
    mirror_up(repo.path, remote.target, tmp_path / "tmp", opens)
    remote.control(plain_names=True)
    assert len(remote.target.list("data")) == 2
    # An entry that can't be read is an error, never a file that "isn't there".
    remote.control(unreadable_name=True)
    with pytest.raises(TargetError, match="looks different"):
        remote.target.list("data")


@pytest.mark.parametrize(
    ("faults", "words"),
    [({"expired": True}, "Session expired"), ({"hang": True}, "didn't finish")],
    ids=["expired", "hang"],
)
def test_a_session_that_stops_working_is_said_in_words(faults, words, make_remote, monkeypatch):
    remote = make_remote("proton")
    run = proc.run_program
    if faults.get("hang"):
        monkeypatch.setattr(
            proc, "run_program", lambda argv, **o: run(argv, **o | {"timeout_s": 2})
        )
    remote.control(**faults)
    with pytest.raises(TargetError, match=words):
        remote.target.list("data")
