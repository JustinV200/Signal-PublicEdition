"""switch_model and subagent_model over IPC: what each refuses, and what the parent is told."""

from pathlib import Path

import pytest
from support.fakes import UNKNOWN_MODEL

from claude_sessions.daemon.tree import REGISTRY
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio


async def idle_main(daemon, repo: Path) -> str:
    main = await daemon.call("ensure_main", repo=str(repo))
    await daemon.wait_for_state(main["id"], "idle")
    return main["id"]


def start_subagent(agent: str, description: str = "Check\nthe setup") -> None:
    call = {"type": "tool_use", "agent": agent, "name": "Agent", "tool_use_id": "toolu_1"}
    REGISTRY.apply({**call, "input": {"description": description, "model": "sonnet"}})


async def ask(daemon, agent: str, model: str, when: str = "next"):
    args = {"agent": agent, "subagent": "toolu_1", "model": model, "when": when}
    return await daemon.call("subagent_model", **args)


async def test_switch_same_source(daemon, repo: Path) -> None:
    agent = await idle_main(daemon, repo)

    reply = await daemon.call("switch_model", agent=agent, model="opus")

    assert reply == {"state": "switched", "label": "Opus"}
    node = (await daemon.call("tree"))["main"]
    assert (node["model"], node["model_why"]) == ("opus", "You picked it.")


async def test_switch_other_source_refused(daemon, repo: Path) -> None:
    agent = await idle_main(daemon, repo)

    with pytest.raises(DaemonRequestError, match="Local models are off in Settings > Models."):
        await daemon.call("switch_model", agent=agent, model="local/warm")


async def test_switch_above_cap_refused(daemon, repo: Path, model_files) -> None:
    agent = await idle_main(daemon, repo)
    model_files[1].write_text('{"version": 1, "highest": "opus"}', encoding="utf-8")

    with pytest.raises(DaemonRequestError, match=r"Above the highest model.*\(opus\)"):
        await daemon.call("switch_model", agent=agent, model="fable")

    assert daemon.factory.clients[0].models == []


async def test_switch_error_is_the_cause_only(daemon, repo: Path) -> None:
    agent = await idle_main(daemon, repo)

    with pytest.raises(DaemonRequestError) as error:
        await daemon.call("switch_model", agent=agent, model=UNKNOWN_MODEL)

    assert str(error.value) == f"Model '{UNKNOWN_MODEL}' not found"


@pytest.mark.parametrize("model", ["opus[1m]", "claude-opus-5-6", "best", "local/warm"])
async def test_subagent_takes_only_the_four_aliases(daemon, repo: Path, model) -> None:
    agent = await idle_main(daemon, repo)
    start_subagent(agent)

    with pytest.raises(DaemonRequestError, match="haiku, sonnet, opus or fable"):
        await ask(daemon, agent, model)

    reply = await ask(daemon, agent, "haiku")
    await daemon.wait_for_state(agent, "idle")

    assert reply == {"asked": True}
    sent = daemon.factory.clients[0].queries[-1]
    assert '"Check the setup"' in sent and 'model "haiku"' in sent


async def test_subagent_model_above_cap_refused(daemon, repo: Path, model_files) -> None:
    agent = await idle_main(daemon, repo)
    start_subagent(agent)
    model_files[1].write_text('{"version": 1, "highest": "sonnet"}', encoding="utf-8")

    with pytest.raises(DaemonRequestError, match="Above the highest model"):
        await ask(daemon, agent, "opus", when="now")

    assert len(daemon.factory.clients[0].queries) == 1
