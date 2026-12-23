"""reload_tools over the fake adapter: idle agents restart now, busy ones at turn end (m2-d04)."""

from pathlib import Path

import pytest
from support.fakes import fake_reply

from claude_sessions.daemon.tree import REGISTRY

pytestmark = pytest.mark.asyncio

UNMANAGED_ID = "99999999-9999-4999-8999-999999999999"


def _hold_turns_that_start_with_hold(prompt: str, session_id: str) -> list:
    """Answer normally, except a "hold" prompt never ends its turn (a busy agent)."""
    return [] if prompt.startswith("hold") else fake_reply(prompt, session_id)


async def test_reload_restarts_idle_agents_defers_busy_and_skips_adopted(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    daemon.adapter.reply = _hold_turns_that_start_with_hold
    main = await daemon.call("ensure_main", repo=str(repo))
    busy = await daemon.call("create_manager", repo=str(repo), prompt="hold on")
    # Idle, but a background subagent is still running, so a stop would kill it.
    with_subagent = await daemon.call("create_manager", repo=str(repo), prompt="spawn")
    daemon.transcript_cwds[UNMANAGED_ID] = repo
    adopted = await daemon.call("resume", session=UNMANAGED_ID, prompt="adopted")
    await daemon.wait_for_state(with_subagent["id"], "idle")
    REGISTRY.apply(
        {
            "agent": with_subagent["id"],
            "type": "tool_use",
            "name": "Task",
            "tool_use_id": "tu-sub",
            "input": {"description": "long job"},
        }
    )
    await daemon.call("send", id=busy["id"], prompt="queued while busy")
    before = len(daemon.adapter.sessions)

    result = await daemon.call("reload_tools")
    again = await daemon.call("reload_tools")

    # Main (idle) has a new process now, same id, resumed from its own transcript.
    assert result["reloaded"] == [main["id"]]
    assert set(result["deferred"]) == {busy["id"], with_subagent["id"]}
    assert [s["id"] for s in result["skipped"]] == [adopted["id"]]
    assert again["reloaded"] == [main["id"]]  # Main again; nothing new for the busy two.
    assert len(daemon.adapter.sessions) == before + 2
    assert daemon.adapter.sessions[0].is_closed

    # The busy manager's turn is cut off: its queued message still arrives, then it reloads.
    busy_agent = daemon.adapter.sessions[1]
    await daemon.call("interrupt", id=busy["id"])
    await daemon.until(lambda: len(daemon.adapter.sessions) == before + 3)
    assert busy_agent.prompts == ["hold on", "queued while busy"]
    assert daemon.adapter.sessions[-1].spec.resume == busy_agent.session_id

    # The subagent finishes: only then does its manager reload.
    REGISTRY.apply(
        {
            "agent": with_subagent["id"],
            "type": "subagent_status",
            "tool_use_id": "tu-sub",
            "status": "completed",
            "summary": "done",
        }
    )
    await daemon.until(lambda: len(daemon.adapter.sessions) == before + 4)
    assert daemon.adapter.sessions[2].is_closed

    # The adopted session was never stopped or relaunched.
    assert (await daemon.call("status", id=adopted["id"]))["is_live"] is True
    REGISTRY.reload()


async def test_repo_reload_waits_for_the_next_prompt_and_skips_other_repos(
    fake_adapter_daemon, repo: Path, tmp_path: Path
) -> None:
    daemon = fake_adapter_daemon
    other = tmp_path / "Other"
    other.mkdir()
    main = await daemon.call("ensure_main", repo=str(repo))
    elsewhere = await daemon.call("create_manager", repo=str(other), prompt="hi")
    await daemon.wait_for_state(elsewhere["id"], "idle")
    before = len(daemon.adapter.sessions)

    result = await daemon.call("reload_tools", repo=str(repo))

    assert result["pending"] == [main["id"]]
    assert result["skipped"] == [{"id": elsewhere["id"], "reason": "another repo"}]
    assert len(daemon.adapter.sessions) == before  # nothing restarted yet

    await daemon.call("send", id=main["id"], prompt="hello")
    assert len(daemon.adapter.sessions) == before + 1
    assert daemon.adapter.sessions[-1].spec.resume == daemon.adapter.sessions[0].session_id
    assert daemon.adapter.sessions[-1].prompts[0] == "hello"  # not RELOAD_PROMPT

    await daemon.call("send", id=main["id"], prompt="again")
    assert len(daemon.adapter.sessions) == before + 1
