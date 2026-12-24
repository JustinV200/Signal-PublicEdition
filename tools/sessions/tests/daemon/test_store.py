"""SessionStore: pruning on save, and migrating an old sessions.json to agents.json."""

import asyncio
import json
import os
import time
from pathlib import Path

import pytest
from support.fakes import FakeAdapter
from support.records import make_record, write_legacy_sessions

from claude_sessions.agents import SessionIdentified
from claude_sessions.daemon.session import (
    AgentRole,
    SessionState,
    SessionStore,
    migrate_sessions_file,
)
from claude_sessions.daemon.session.store import MAX_STORED_SESSIONS


def test_save_keeps_the_newest_records_and_every_live_one_and_main(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "agents.json")
    old_live = make_record(0, SessionState.IDLE)
    old_main = make_record(1, SessionState.STOPPED, AgentRole.MAIN)
    old_job = make_record(1, SessionState.ERROR)  # Its first message was never delivered.
    old_job.id, old_job.first_prompts = "s-unsent", ["the job"]
    old_named = make_record(1)
    old_named.id, old_named.named = "s-named", "0a1b2c3d"
    finished = [make_record(i) for i in range(2, MAX_STORED_SESSIONS + 7)]

    store.save([old_live, old_main, old_job, old_named, *finished])

    loaded = {record.id: record for record in store.load()}
    kept_ids = set(loaded)
    newest = {record.id for record in finished[-MAX_STORED_SESSIONS:]}
    assert kept_ids == newest | {old_live.id, old_main.id, old_job.id, old_named.id}
    assert loaded[old_named.id].named == "0a1b2c3d"
    assert loaded[old_main.id].named is None


def test_an_old_sessions_file_migrates_once_and_loads_as_managers(tmp_path: Path) -> None:
    legacy, agents = tmp_path / "sessions.json", tmp_path / "agents.json"
    old = [make_record(1), make_record(2, SessionState.IDLE)]
    write_legacy_sessions(legacy, old)

    migrate_sessions_file(agents, legacy)
    loaded = SessionStore(agents).load()

    assert [(r.id, r.role, r.state) for r in loaded] == [
        (r.id, AgentRole.MANAGER, r.state) for r in reversed(old)
    ]
    assert not legacy.exists() and (tmp_path / "sessions.json.migrated").exists()
    # Once agents.json exists, a stray old file is left alone.
    write_legacy_sessions(legacy, [make_record(3)])
    migrate_sessions_file(agents, legacy)
    assert legacy.exists() and len(SessionStore(agents).load()) == 2


@pytest.mark.parametrize("bad_total", ["x", float("nan"), -1, True])
def test_a_bad_cli_total_is_dropped_and_the_record_kept(tmp_path: Path, bad_total: object) -> None:
    store = SessionStore(tmp_path / "agents.json")
    record = make_record(1)
    record.cli_total_usd = bad_total
    store.save([record])

    assert [(r.id, r.cli_total_usd) for r in store.load()] == [(record.id, None)]


def _add_record_key(data: dict) -> None:
    data["agents"][0]["from_later"] = 1


def _break_a_field(data: dict) -> None:
    data["agents"][0]["created_at"] = "x"


def _add_top_key(data: dict) -> None:
    data["from_later"] = {}


@pytest.mark.parametrize(
    ("spoil", "loaded", "copies"),
    [
        (_add_record_key, 2, 1),
        (_break_a_field, 1, 1),
        (_add_top_key, 2, 1),
        (lambda data: None, 2, 0),
    ],
    ids=["unknown record key", "bad field", "unknown top key", "clean"],
)
def test_an_odd_file_is_copied_before_anything_is_lost(
    tmp_path: Path, spoil, loaded: int, copies: int
) -> None:
    path = tmp_path / "agents.json"
    store = SessionStore(path)
    store.save([make_record(1), make_record(2)])
    data = json.loads(path.read_text(encoding="utf-8"))
    spoil(data)
    # Indented, so a copy rewritten from the parsed data wouldn't match.
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    old = path.read_bytes()

    records = store.load()
    store.save(records)
    store.load()

    assert len(records) == loaded
    assert [copy.read_bytes() for copy in tmp_path.glob("agents.json.before-*")] == [old] * copies


def test_a_copy_is_never_repeated_or_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(time, "time", lambda: 1000.0)  # Every load in one second.
    path = tmp_path / "agents.json"
    store = SessionStore(path)

    for content in (b'{"agents":[],"a":1}', b'{"agents":[],"a":1}', b'{"agents":[],"b":1}'):
        path.write_bytes(content)
        store.load()

    copies = {copy.name: copy.read_bytes() for copy in tmp_path.glob("agents.json.before-*")}
    assert copies == {
        "agents.json.before-1000": b'{"agents":[],"a":1}',
        "agents.json.before-1000-2": b'{"agents":[],"b":1}',
    }


class _FullDisk:
    """A file that takes a few bytes and then fails, as on a full disk."""

    def __init__(self, file) -> None:
        self._file = file

    def __enter__(self) -> "_FullDisk":
        return self

    def __exit__(self, *error: object) -> None:
        self._file.close()

    def write(self, content: bytes) -> None:
        self._file.write(content[:3])
        raise OSError("disk full")


def test_a_half_written_copy_is_removed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "agents.json"
    path.write_bytes(b'{"agents":[],"a":1}')
    real_open = Path.open

    def open_on_full_disk(self: Path, mode: str = "r", *args, **kwargs):
        file = real_open(self, mode, *args, **kwargs)
        return _FullDisk(file) if mode == "xb" else file

    monkeypatch.setattr(Path, "open", open_on_full_disk)

    assert SessionStore(path).load() == []
    assert [file.name for file in tmp_path.iterdir()] == ["agents.json"]


@pytest.mark.parametrize("is_read_only", [False, True], ids=["daemon", "read only"])
def test_a_file_that_isnt_utf8_is_unreadable(tmp_path: Path, is_read_only: bool) -> None:
    path = tmp_path / "agents.json"
    path.write_bytes(b"\xff\xfe")

    assert SessionStore(path).load(is_read_only=is_read_only) == []

    [left] = tmp_path.iterdir()
    assert left.read_bytes() == b"\xff\xfe"
    assert left.name.startswith("agents.json" if is_read_only else "agents.json.corrupt-")
    assert (left == path) is is_read_only


def test_a_lone_surrogate_does_not_stop_saving(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "agents.json")
    odd = make_record(1)
    odd.last_texts = ["\ud800"]

    store.save([odd, make_record(2)])

    assert {r.id: r.last_texts for r in store.load()} == {odd.id: ["\ud800"], "s-00000002": []}


def test_a_busy_file_is_tried_once_more(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = SessionStore(tmp_path / "agents.json")
    store.save([make_record(1)])
    real_replace = os.replace
    refusals = [PermissionError("open elsewhere")]

    def busy_replace(source: Path, target: Path) -> None:
        if refusals:
            raise refusals.pop()
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", busy_replace)
    store.save([make_record(2)])
    assert [r.id for r in store.load()] == ["s-00000002"]

    refusals.extend([PermissionError("open elsewhere")] * 2)
    with pytest.raises(PermissionError):
        store.save([make_record(3)])
    assert [r.id for r in store.load()] == ["s-00000002"]


@pytest.mark.asyncio
async def test_a_new_conversation_id_is_on_disk_before_the_turn_ends(
    tmp_path: Path, fake_adapter_daemon, repo: Path
) -> None:
    adapter: FakeAdapter = fake_adapter_daemon.adapter
    # A new id and no TurnEnded: the turn stays open.
    adapter.reply = lambda prompt, session_id: [SessionIdentified("c-new")]
    agent = await fake_adapter_daemon.call("create_manager", repo=str(repo), prompt="a")

    async def has_new_id() -> bool:
        status = await fake_adapter_daemon.call("status", id=agent["id"])
        return status["claude_session_id"] == "c-new"

    for _ in range(500):
        if await has_new_id():
            break
        await asyncio.sleep(0.01)
    assert await has_new_id()
    saved = SessionStore(fake_adapter_daemon.records_file).load()
    assert [(r.claude_session_id, r.state) for r in saved] == [("c-new", SessionState.WORKING)]
