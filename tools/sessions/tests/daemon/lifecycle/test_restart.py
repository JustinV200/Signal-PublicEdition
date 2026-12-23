"""Agent lifecycle over the fake adapter: main's keeper, the restart op and ensure_main (d07)."""

from pathlib import Path

import pytest

pytestmark = pytest.mark.asyncio


async def _notes(watcher, agent_id: str) -> list[str]:
    """The texts of the notes a closed watcher saw for agent_id."""
    return [e["text"] async for e in watcher if e["type"] == "note" and e["agent"] == agent_id]


async def test_main_comes_back_from_its_handoff_after_its_cli_dies(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    await daemon.run_main_keeper()
    main = await daemon.call("ensure_main", repo=str(repo))
    await daemon.wait_for_state(main["id"], "idle")
    handoff = daemon.state_dir / "handoffs" / "main.md"
    handoff.parent.mkdir()
    handoff.write_text("# Handoff\n", encoding="utf-8")
    daemon.manager.session(main["id"]).record.last_handoff = str(handoff)
    watcher = daemon.bus.subscribe("test")

    daemon.adapter.sessions[0].die()
    await daemon.until(lambda: len(daemon.adapter.sessions) == 2)
    status = await daemon.wait_for_state(main["id"], "idle")
    watcher.close()

    fresh = daemon.adapter.sessions[1]
    # A fresh Claude session told to read the handoff, under the same agent id.
    assert fresh.spec.resume is None and str(handoff) in fresh.prompts[0]
    # Both launches run as main, so they get main's prompt, tool limits and role env.
    assert {(s.spec.role, s.spec.agent_id) for s in daemon.adapter.sessions} == {
        ("main", main["id"])
    }
    assert status["id"] == main["id"] and status["claude_session_id"] == fresh.session_id
    assert "Main restarted after its process exited." in await _notes(watcher, main["id"])


async def test_a_dead_manager_reads_error_until_restart_resumes_it(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    await daemon.run_main_keeper()
    await daemon.call("ensure_main", repo=str(repo))
    manager = await daemon.call("create_manager", repo=str(repo), prompt="work")
    await daemon.wait_for_state(manager["id"], "idle")
    agent = daemon.adapter.sessions[1]

    agent.die()
    dead = await daemon.wait_for_state(manager["id"], "error")
    # The keeper leaves managers alone.
    assert dead["is_live"] is False and len(daemon.adapter.sessions) == 2

    restarted = await daemon.call("restart", id=manager["id"])
    await daemon.wait_for_state(manager["id"], "idle")

    # No handoff, so its own transcript is resumed, under the same agent id.
    assert restarted["id"] == manager["id"]
    assert daemon.adapter.sessions[2].spec.resume == agent.session_id


async def test_the_keeper_gives_up_and_ensure_main_starts_main_with_a_fresh_count(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    await daemon.run_main_keeper()
    main = await daemon.call("ensure_main", repo=str(repo))
    watcher = daemon.bus.subscribe("test")

    # The first death and 3 restarts that each die again: the 4th death gives up.
    for deaths in range(4):
        await daemon.until(lambda count=deaths + 1: len(daemon.adapter.sessions) == count)
        daemon.adapter.sessions[deaths].die()
    stopped = await daemon.wait_for_state(main["id"], "stopped")
    watcher.close()

    assert stopped["is_live"] is False and len(daemon.adapter.sessions) == 4
    assert any(note.startswith("Main stopped") for note in await _notes(watcher, main["id"]))

    started = await daemon.call("ensure_main")
    assert (started["id"], started["state"]) == (main["id"], "working")
    # The count was reset, so the keeper restarts the next death again.
    daemon.adapter.sessions[4].die()
    await daemon.until(lambda: len(daemon.adapter.sessions) == 6)
