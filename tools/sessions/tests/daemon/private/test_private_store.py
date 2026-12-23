"""Private records have a file of their own, which nothing else reads."""

import os
from pathlib import Path

import pytest
from support.private_jobs import CANARY
from support.records import make_record

from claude_sessions.daemon import SessionStore
from claude_sessions.daemon.session.private.job import PrivateJob
from claude_sessions.daemon.session.store import MAX_STORED_SESSIONS


def _private(number: int):
    record = make_record(number)
    record.name = CANARY
    record.private = PrivateJob(("shell",), first_prompt=CANARY, waiting_for="waiting")
    record.owner_request = "r" * 32
    return record


def _store(folder: Path) -> SessionStore:
    return SessionStore(folder / "agents.json", folder / "private-agents.json")


def test_never_in_agents_json(tmp_path: Path) -> None:
    _store(tmp_path).save([make_record(0), _private(1)])

    assert CANARY not in (tmp_path / "agents.json").read_text(encoding="utf-8")
    loaded = {record.id: record for record in _store(tmp_path).load()}
    assert loaded["s-00000001"].private == _private(1).private
    assert loaded["s-00000001"].owner_request == "r" * 32
    assert loaded["s-00000000"].private is None
    if os.name != "nt":
        assert (tmp_path / "private-agents.json").stat().st_mode & 0o777 == 0o600


def test_a_private_file_that_cant_be_written_does_not_stop_the_ordinary_one(
    tmp_path: Path,
) -> None:
    (tmp_path / "private-agents.json").mkdir()  # Nothing can replace a folder.
    with pytest.raises(OSError):
        _store(tmp_path).save([make_record(0), _private(1)])

    ordinary = SessionStore(tmp_path / "agents.json").load()
    assert [record.id for record in ordinary] == [make_record(0).id]


def test_older_store_does_not_see_it(tmp_path: Path) -> None:
    _store(tmp_path).save([_private(1)])
    # An older daemon after a rollback, and `sessions land`, read agents.json alone.
    assert SessionStore(tmp_path / "agents.json").load() == []


def test_more_than_the_ordinary_cap_are_all_kept(tmp_path: Path) -> None:
    _store(tmp_path).save([_private(n) for n in range(MAX_STORED_SESSIONS + 5)])
    assert len(_store(tmp_path).load()) == MAX_STORED_SESSIONS + 5


def test_an_unreadable_file_is_moved_aside_and_never_made_ordinary(tmp_path: Path) -> None:
    (tmp_path / "private-agents.json").write_text("{broken " + CANARY)
    assert _store(tmp_path).load() == []
    assert not (tmp_path / "private-agents.json").exists()
    assert len(list(tmp_path.glob("private-agents.json.corrupt-*"))) == 1


def test_a_record_with_a_broken_job_is_not_loaded_at_all(tmp_path: Path) -> None:
    _store(tmp_path).save([_private(1)])
    path = tmp_path / "private-agents.json"
    path.write_text(path.read_text().replace('"allow":["shell"]', '"allow":7'))
    assert _store(tmp_path).load() == []


def test_with_no_private_agent_nothing_new_is_written(tmp_path: Path) -> None:
    ordinary = make_record(0)
    _store(tmp_path).save([ordinary])
    plain = tmp_path / "plain"
    SessionStore(plain / "agents.json").save([ordinary])

    assert not (tmp_path / "private-agents.json").exists()
    assert (tmp_path / "agents.json").read_bytes() == (plain / "agents.json").read_bytes()
