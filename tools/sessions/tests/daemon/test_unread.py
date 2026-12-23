"""Unread: which things count as a visible chat message, mark_read, and persistence."""

from pathlib import Path

import pytest
from support.fakes import assistant_text, result
from support.records import make_record

from claude_sessions.daemon.session import SessionRecord, SessionStore

pytestmark = pytest.mark.asyncio

WAIT_PROMPT = "[Signal wait] Your wait i-1 fired"


async def failing_turn(client, prompt: str) -> None:
    """A script whose turn ends in an error."""
    session_id = client.options.session_id or client.options.resume
    client.emit(assistant_text("partial"))
    client.emit(result(session_id, "", subtype="error_during_execution"))


async def make_manager(daemon, repo: Path) -> str:
    agent = await daemon.call("create_manager", repo=str(repo), prompt="a")
    await daemon.wait_for_state(agent["id"], "idle")
    return agent["id"]


async def node_of(daemon, agent_id: str) -> dict:
    tree = await daemon.call("tree")
    return next(n for n in tree["managers"] if n["id"] == agent_id)


async def finished_turn(daemon, agent_id: str) -> None:
    await daemon.call("send", id=agent_id, prompt="again")
    await daemon.wait_for_state(agent_id, "idle")


async def quiet_turn(daemon, agent_id: str) -> None:
    await daemon.manager.session(agent_id).send("handoff please", is_quiet=True)
    await daemon.wait_for_state(agent_id, "idle")


async def wait_turn(daemon, agent_id: str) -> None:
    await daemon.call("send", id=agent_id, prompt=WAIT_PROMPT)
    await daemon.wait_for_state(agent_id, "idle")
    # The reply counts, but the fired wait itself is not the owner's interaction.
    assert (await node_of(daemon, agent_id))["last_interaction_at"] is None


def publishes(kind: str):
    async def publish(daemon, agent_id: str) -> None:
        daemon.bus.publish(agent_id, None, kind, {})

    return publish


# (action after the first normal turn, extra messages it adds)
CASES = {
    "finished_turn": (finished_turn, 1),
    "quiet_turn": (quiet_turn, 0),
    "wait_turn_reply_counts_wait_is_no_interaction": (wait_turn, 1),
    "question": (publishes("question"), 1),
    "approval": (publishes("approval"), 1),
    "question_resolved": (publishes("question_resolved"), 0),
    "tool_use": (publishes("tool_use"), 0),
    "subagent": (publishes("subagent"), 0),
    "ctx": (publishes("ctx"), 0),
}


@pytest.mark.parametrize(("action", "added"), CASES.values(), ids=CASES.keys())
async def test_visible_messages_count(daemon, repo: Path, action, added: int) -> None:
    agent_id = await make_manager(daemon, repo)
    before = (await node_of(daemon, agent_id))["unread"]
    assert before == 1  # The first turn's reply.

    await action(daemon, agent_id)

    node = await node_of(daemon, agent_id)
    assert node["unread"] == before + added


async def test_failed_turn_adds_no_message(daemon, repo: Path) -> None:
    daemon.factory.script = failing_turn  # Clients built from now on fail their first turn.
    agent = await daemon.call("create_manager", repo=str(repo), prompt="a")

    await daemon.wait_for_state(agent["id"], "error")

    assert (await node_of(daemon, agent["id"]))["unread"] == 0


async def test_mark_read_one_and_all_reset_unread(daemon, repo: Path) -> None:
    first, second = await make_manager(daemon, repo), await make_manager(daemon, repo)
    assert await daemon.call("mark_read", id=first) == {"read": [first]}
    assert [(await node_of(daemon, a))["unread"] for a in (first, second)] == [0, 1]

    await finished_turn(daemon, first)
    assert (await node_of(daemon, first))["unread"] == 1
    assert sorted((await daemon.call("mark_read"))["read"]) == sorted([first, second])
    assert [(await node_of(daemon, a))["unread"] for a in (first, second)] == [0, 0]

    await finished_turn(daemon, second)
    assert (await node_of(daemon, second))["unread"] == 1


async def test_unread_survives_reload(daemon, repo: Path) -> None:
    agent_id = await make_manager(daemon, repo)
    await finished_turn(daemon, agent_id)
    await daemon.call("mark_read", id=agent_id)
    await finished_turn(daemon, agent_id)

    saved = {r.id: r for r in SessionStore(daemon.records_file).load()}[agent_id]

    assert (saved.message_seq, saved.last_read_message_id) == (3, 2)
    old = make_record(1).to_json()
    for key in ("message_seq", "last_message_at", "last_read_message_id"):
        del old[key]
    assert SessionRecord.from_json(old).unread == 0


async def test_stopped_turn_adds_no_message(fake_adapter_daemon, repo: Path) -> None:
    daemon = fake_adapter_daemon
    agent_id = (await daemon.call("start", repo=str(repo), prompt="first"))["id"]
    await daemon.wait_for_state(agent_id, "idle")  # Its reply is now last_texts' newest.
    daemon.adapter.sessions[0].reply = (
        lambda prompt, session_id: []
    )  # The next turn never ends by itself.
    await daemon.call("mark_read", id=agent_id)

    await daemon.call("send", id=agent_id, prompt="busy")
    await daemon.call("interrupt", id=agent_id)
    await daemon.wait_for_state(agent_id, "idle")

    assert (await node_of(daemon, agent_id))["unread"] == 0
