"""What Signal remembers about conversations: it outlives the record, survives old daemons, is
pruned mark-last, and an unreadable mark counts for that agent only."""

import dataclasses
import json
from pathlib import Path

import pytest
from support.marked import ROOM, mark_of, saved, saved_mark, start_main, start_manager
from support.records import make_record

from claude_sessions.daemon import room_mark
from claude_sessions.daemon.lifecycle import restart_agent
from claude_sessions.daemon.room_mark import Cause, ConversationMemory, RoomMark
from claude_sessions.daemon.session import Control, SessionState, SessionStore

# The keys a record had before marks: a new one would make an older daemon drop the agent.
OLD_KEYS = frozenset(
    {
        "id", "repo_name", "repo_path", "claude_session_id", "model", "permission_mode",
        "state", "created_at", "updated_at", "cost_usd", "cli_total_usd", "last_texts",
        "error", "role", "name", "parent", "worktree", "branch", "ctx_pct", "current_task",
        "compaction_count", "last_handoff", "progress_pct", "next_step", "scratch",
        "last_interaction_at", "pinned_at", "message_seq", "last_message_at",
        "last_read_message_id", "room_origin", "room_policy",
    }
)  # fmt: skip
UNSEEN = "99999999-8888-7777-6666-555555555555"


async def _lose(daemon, repo: Path, agent_id: str, how: str) -> None:
    """Get rid of the record, or move it to another conversation."""
    session = daemon.manager.session(agent_id)
    if how == "removed":
        await daemon.call("remove_agent", id=agent_id)
    elif how == "cleared":
        await session.control(Control.CLEAR)
        await daemon.wait_for_state(agent_id, "idle")
    elif how == "handoff restart":
        handoff = repo / "handoff.md"
        handoff.write_text("carry on", encoding="utf-8")
        await daemon.call("stop", id=agent_id)
        session.record.last_handoff = str(handoff)
        await restart_agent(daemon.manager, agent_id)
        await daemon.wait_for_state(agent_id, "idle")
    elif how == "daemon restart":
        await daemon.manager.stop_all()
        await daemon.crash_and_restart()
    else:  # Pushed out by the record cap.
        await daemon.call("stop", id=agent_id)
        session.record.updated_at = 0.0
        for number in range(101):
            record = make_record(number)
            daemon.manager.add_session(record)
        daemon.manager.note_interaction(agent_id)
        await daemon.manager.stop_all()
        await daemon.crash_and_restart()


@pytest.mark.parametrize("is_marked", [True, False], ids=["marked", "unmarked"])
@pytest.mark.parametrize(
    "how", ["removed", "cleared", "handoff restart", "daemon restart", "record cap"]
)
@pytest.mark.asyncio
async def test_a_mark_outlives_its_record(
    fake_adapter_daemon, repo: Path, how: str, is_marked: bool
) -> None:
    daemon = fake_adapter_daemon
    agent_id = await start_manager(daemon, repo, **({"room_text": ROOM} if is_marked else {}))
    before = daemon.manager.session(agent_id).record.claude_session_id

    await _lose(daemon, repo, agent_id, how)

    ids = {session.record.id for session in daemon.manager.all_sessions()}
    if agent_id in ids:  # Still there: stop it, then reopen the first conversation.
        await daemon.call("remove_agent", id=agent_id)
    daemon.transcript_cwds.update({before: repo, UNSEEN: repo})
    reopened = await daemon.call("resume", session=before, prompt="again")
    mark = await mark_of(daemon, reopened["id"])
    if is_marked:
        assert (mark["cause"], mark["room"]) == ("room_text", ROOM)
    else:
        assert mark is None
    unseen = await daemon.call("resume", session=UNSEEN, prompt="hi")
    assert (await mark_of(daemon, unseen["id"]))["cause"] == "unknown_history"


def test_an_older_daemon_keeps_every_agent(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "agents.json")
    record = make_record(1)
    record.add_mark(RoomMark(Cause.ROOM_TEXT, ROOM, at=record.created_at))
    record.needs_owner_at = 5.0
    store.save([record])
    data = json.loads((tmp_path / "agents.json").read_text(encoding="utf-8"))
    assert all(set(entry) <= OLD_KEYS for entry in data["agents"])

    # A file from a daemon that keeps no map: room_origin alone still marks.
    del data["conversations"]
    (tmp_path / "agents.json").write_text(json.dumps(data), encoding="utf-8")
    (loaded,) = store.load()
    assert (loaded.room_mark.cause, loaded.room_mark.room) == (Cause.ROOM_TEXT, ROOM)


def test_pruning_never_drops_a_mark_for_an_unmarked_entry(monkeypatch) -> None:
    monkeypatch.setattr(room_mark.memory, "MAX_ENTRIES", 3)
    memory = ConversationMemory()
    mark = RoomMark(Cause.ROOM_TEXT, ROOM)
    memory.note("old-marked", mark, None, 1.0)
    memory.note("weak", RoomMark(Cause.UNKNOWN_HISTORY), None, 2.0)
    for number in range(4):
        memory.note(f"plain-{number}", None, None, 10.0 + number)

    memory.prune({"plain-0"})

    assert [key for key in memory.to_json()] == ["old-marked", "weak", "plain-0"]


def _damage(data: dict, case: str, claude_id: str) -> None:
    entry = data["conversations"][claude_id]
    if case == "bad entry":
        data["conversations"][claude_id] = "junk"
    elif case == "missing key":
        entry["mark"] = {"cause": "room_text"}
    elif case == "no entry":
        del data["conversations"][claude_id]
    elif case == "map damaged":
        data["conversations"] = ["junk"]


@pytest.mark.parametrize("case", ["bad entry", "missing key", "no entry", "map damaged"])
@pytest.mark.parametrize("who", ["main", "manager"])
@pytest.mark.asyncio
async def test_an_unreadable_mark_counts_for_that_agent_only(
    fake_adapter_daemon, repo: Path, case: str, who: str
) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo)
    other = await start_manager(daemon, repo)
    target = main if who == "main" else other
    claude_id = daemon.manager.session(target).record.claude_session_id
    await daemon.manager.stop_all()
    data = saved(daemon)
    _damage(data, case, claude_id)
    daemon.records_file.write_text(json.dumps(data), encoding="utf-8")

    await daemon.crash_and_restart()

    assert (await mark_of(daemon, target))["cause"] == "unknown_history"
    bystander = other if who == "main" else main
    if case != "map damaged":
        assert await mark_of(daemon, bystander) is None
    if who == "main":
        await daemon.call("ensure_main", repo=str(repo))
        fresh = await start_manager(daemon, repo)
        assert await mark_of(daemon, fresh) is None


@pytest.mark.parametrize(
    ("change", "cause", "has_time"),
    [
        ({"cause": "something_new", "extra": 1}, "room_text", True),
        ({"at": -1.0}, "room_text", False),
        ({"at": 1e11}, "room_text", False),
        ({"at": 10**400}, "room_text", False),
    ],
)
@pytest.mark.asyncio
async def test_an_odd_saved_mark_still_spreads(
    fake_adapter_daemon, repo: Path, change: dict, cause: str, has_time: bool
) -> None:
    daemon = fake_adapter_daemon
    agent_id = await start_manager(daemon, repo, room_text=ROOM)
    claude_id = daemon.manager.session(agent_id).record.claude_session_id
    await daemon.manager.stop_all()
    data = saved(daemon)
    data["conversations"][claude_id]["mark"].update(change)
    for record in data["agents"]:
        record["room_origin"] = None  # So only the entry speaks for the mark.
    daemon.records_file.write_text(json.dumps(data), encoding="utf-8")

    await daemon.crash_and_restart()  # load, then save
    await daemon.crash_and_restart()

    mark = await mark_of(daemon, agent_id)
    assert (mark["cause"], mark["at"] is not None) == (cause, has_time)
    assert (await daemon.call("tree"))["managers"]
    assert saved_mark(daemon, claude_id)["cause"] == cause


@pytest.mark.asyncio
async def test_an_adopted_session_that_switches_conversation_takes_the_right_mark(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo)
    marked = await start_manager(daemon, repo, room_text=ROOM)
    marked_conversation = daemon.manager.session(marked).record.claude_session_id
    ids = {}
    for name in ("to marked", "to outside"):
        claude_id = f"00000000-0000-0000-0000-{len(ids):012d}"
        daemon.transcript_cwds[claude_id] = repo
        ids[name] = (await daemon.call("resume", session=claude_id, prompt="x"))["id"]
    for agent_id in ids.values():
        await daemon.wait_for_state(agent_id, "idle")
    switched = {"to marked": marked_conversation, "to outside": UNSEEN}
    for name, agent_id in ids.items():
        session = daemon.manager.session(agent_id)
        session.record.room_mark = session.record.room_origin = None  # Unmarked before.
        session._deps = dataclasses.replace(session._deps, can_control=False)
        session._set_claude_session_id(switched[name])

    assert (await mark_of(daemon, ids["to marked"]))["cause"] == "room_text"
    hidden = await daemon.call("status", id=ids["to marked"], sender=main)
    assert "withheld" in hidden
    assert (await mark_of(daemon, ids["to outside"]))["cause"] == "unknown_history"
    await daemon.manager.stop_all()
    await daemon.crash_and_restart()
    assert (await mark_of(daemon, ids["to outside"]))["cause"] == "unknown_history"

    # Our own clear of a reopened manager (role "adopted", unmarked) stays unmarked.
    daemon.transcript_cwds["22222222-0000-0000-0000-000000000000"] = repo
    plain = await start_manager(daemon, repo)
    conversation = daemon.manager.session(plain).record.claude_session_id
    await daemon.call("remove_agent", id=plain)
    daemon.transcript_cwds[conversation] = repo
    reopened = (await daemon.call("resume", session=conversation, prompt="y"))["id"]
    await daemon.wait_for_state(reopened, "idle")
    await daemon.manager.session(reopened).control(Control.CLEAR)
    await daemon.wait_for_state(reopened, "idle")
    assert await mark_of(daemon, reopened) is None
    assert daemon.manager.session(reopened).record.state is SessionState.IDLE
