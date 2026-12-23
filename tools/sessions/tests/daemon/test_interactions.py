"""Interaction stamps and pins: which ops move a manager up Home's list, and that pins persist."""

import json
from pathlib import Path

import pytest
from support.records import make_record

from claude_sessions.daemon.session import SessionRecord, SessionStore
from claude_sessions.ipc import DaemonRequestError


def stamp_of(tree: dict, agent_id: str):
    return next(n for n in tree["managers"] if n["id"] == agent_id)["last_interaction_at"]


async def make_manager(daemon, repo: Path) -> str:
    agent = await daemon.call("create_manager", repo=str(repo), prompt="a")
    await daemon.wait_for_state(agent["id"], "idle")
    return agent["id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("op", ["send", "stop_and_send", "note_interaction"])
async def test_ops_that_reach_a_manager_stamp_last_interaction(daemon, repo: Path, op: str) -> None:
    agent_id = await make_manager(daemon, repo)
    assert stamp_of(await daemon.call("tree"), agent_id) is None

    extra = {} if op == "note_interaction" else {"prompt": "more"}
    await daemon.call(op, id=agent_id, **extra)

    assert stamp_of(await daemon.call("tree"), agent_id) is not None


@pytest.mark.asyncio
async def test_agents_own_turn_and_internal_sends_do_not_stamp(daemon, repo: Path) -> None:
    agent_id = await make_manager(daemon, repo)

    # A daemon-internal send, then a fired wait (the scheduler sends it through the send op).
    await daemon.manager.send(agent_id, "internal")
    await daemon.call("send", id=agent_id, prompt="[Signal wait] Your wait i-1 fired")
    await daemon.wait_for_state(agent_id, "idle")
    assert stamp_of(await daemon.call("tree"), agent_id) is None

    await daemon.call("send", id=agent_id, prompt="from the owner")
    assert stamp_of(await daemon.call("tree"), agent_id) is not None


@pytest.mark.asyncio
async def test_pin_persists_and_main_cannot_be_pinned(daemon, repo: Path) -> None:
    main = await daemon.call("ensure_main", repo=str(repo))
    agent_id = await make_manager(daemon, repo)

    assert await daemon.call("pin_agent", id=agent_id, pinned=True) == {
        "id": agent_id,
        "pinned": True,
    }

    saved = {r.id: r for r in SessionStore(daemon.records_file).load()}
    assert saved[agent_id].pinned_at is not None
    node = (await daemon.call("tree"))["managers"][0]
    assert node["pinned"] is True
    with pytest.raises(DaemonRequestError, match="can't be pinned"):
        await daemon.call("pin_agent", id=main["id"], pinned=True)
    await daemon.call("pin_agent", id=agent_id, pinned=False)
    assert (await daemon.call("tree"))["managers"][0]["pinned"] is False


def test_old_record_without_the_new_fields_loads() -> None:
    data = make_record(1).to_json()
    del data["last_interaction_at"], data["pinned_at"]

    record = SessionRecord.from_json(data)

    assert (record.last_interaction_at, record.pinned_at) == (None, None)


@pytest.mark.asyncio
async def test_subagent_transcript_op_is_read_only_and_maps_errors(
    daemon, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = await daemon.call("create_manager", repo=str(repo), prompt="a")
    claude_id = agent["claude_session_id"]
    folder = tmp_path / "claude" / "projects" / "C--x" / claude_id / "subagents"
    folder.mkdir(parents=True)
    meta = {"agentType": "general-purpose", "toolUseId": "toolu_9", "description": "dig"}
    (folder / "agent-a1.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    log = folder / "agent-a1.jsonl"
    log.write_text(json.dumps({"type": "user", "message": {"content": "go"}}) + "\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    before = (log.read_bytes(), log.stat().st_mtime_ns)

    assert await daemon.call("subagent_transcript", id=agent["id"], sub="toolu_none") == {
        "found": False
    }
    page = await daemon.call("subagent_transcript", id=agent["id"], sub="toolu_9")
    assert page["prompt"]["text"] == "go"
    with pytest.raises(DaemonRequestError, match="replaced"):
        await daemon.call("subagent_transcript", id=agent["id"], sub="toolu_9", after=10_000)
    assert (log.read_bytes(), log.stat().st_mtime_ns) == before
