"""Moving off a local model and switching models never both act on one agent, and a switch
isn't taken for a helper's end."""

import asyncio

import pytest
from support.fakes import fake_reply

from claude_sessions.agents import TurnEnded
from claude_sessions.daemon.fallback import move as fallback_move
from claude_sessions.daemon.lifecycle.switch_checks import MOVING_OFF_WORDS
from claude_sessions.daemon.session import SWITCHING_WORDS
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.models import Source, source_of

pytestmark = pytest.mark.asyncio


def silent(prompt: str, session_id: str) -> list:
    """A turn that says nothing and doesn't end."""
    return []


async def test_a_switching_agent_isnt_moved_off_its_local_model(world) -> None:
    agent = await world.manager("local/warm")
    world.local.reply = silent  # Its notes turn never ends.
    await world.daemon.call("switch_model", agent=agent, model="opus")

    with pytest.raises(DaemonRequestError, match=SWITCHING_WORDS):
        await world.daemon.call("move_off_local", id=agent, reason="not good enough")

    record = world.session(agent).record
    assert world.session(agent).hold is not None and record.work.moved_from is None


async def test_an_agent_being_moved_off_cant_switch(world, monkeypatch) -> None:
    agent = await world.manager("local/warm")
    release = asyncio.Event()
    real = fallback_move.replacement_prompt

    async def slow(record):
        await release.wait()
        return await real(record)

    monkeypatch.setattr(fallback_move, "replacement_prompt", slow)
    moving = asyncio.create_task(fallback_move.fall_back(world.daemon.manager, agent, "slow"))
    await world.daemon.until(lambda: agent in world.daemon.manager.falling_back)

    with pytest.raises(DaemonRequestError, match=MOVING_OFF_WORDS):
        await world.daemon.call("switch_model", agent=agent, model="opus")
    release.set()
    await moving

    record = world.session(agent).record
    assert source_of(record.model) is Source.CLAUDE and not world.daemon.manager.falling_back


async def test_a_helpers_report_waits_out_its_managers_switch(world) -> None:
    parent = await world.manager()
    world.claude.reply = lambda prompt, sid: (
        [] if "do building" in prompt else fake_reply(prompt, sid)
    )
    helper = (await world.helper(parent, model="opus"))["id"]
    building = world.claude.sessions[-1]
    await world.daemon.until(lambda: building.prompts)
    world.local.reply = silent  # The new model never answers, so the switch stays.
    await world.daemon.call("switch_model", agent=parent, model="local/warm")
    session = world.session(parent)
    await world.daemon.until(lambda: session.hold is not None and world.local.sessions)

    building._events.put_nowait(TurnEnded(building.session_id, "built", False, None, None))
    await world.daemon.wait_for_state(helper, "stopped")
    await asyncio.sleep(0.05)
    assert session.queued_count == 0 and world.session(helper).record.work.is_open

    await world.daemon.call("interrupt", id=parent)  # Called off: it goes back.
    [report] = await world.reports(parent, 1)
    assert report.startswith(f"[Signal helper {helper}] finished:")
